import html
import json
import re
from typing import Any

import httpx

from procure_ai import cache
from procure_ai.config import settings
from procure_ai.models.schemas import LineItem, SupplierCandidate, SupplierDetails
from procure_ai.observability import traced
from procure_ai.services.pricing import parse_price

# FIELD MAP: the only part that depends on the actor (thirdwatch~indiamart-supplier-scraper).
FIELDS: dict[str, list[str]] = {
    "title": ["product_name", "title", "name"],
    "company": ["company_name", "companyName", "company"],
    "city": ["city", "location"],
    "price": ["price"],
    "unit": ["unit", "price_unit"],
    "min_order": ["moq", "min_order"],
    "url": ["product_url", "url", "link"],
    "role": ["business_type", "supplier_type", "type"],
    "rating": ["supplier_rating", "rating"],
    "rating_count": ["rating_count"],
}

# the actor writes full unit words; our price parser knows the short ones
UNIT_WORDS = {
    "kilogram": "kg", "kilograms": "kg", "kg": "kg",
    "piece": "pcs", "pieces": "pcs", "unit": "pcs", "units": "pcs", "number": "pcs",
    "litre": "l", "liter": "l", "litres": "l", "liters": "l",
    "tonne": "ton", "ton": "ton", "metric ton": "ton", "quintal": "quintal",
    "gram": "g", "dozen": "dozen", "bag": "pcs", "box": "pcs", "set": "pcs",
}


def _first(row: dict[str, Any], key: str) -> str | None:
    for name in FIELDS[key]:
        v = row.get(name)
        if v not in (None, "", [], {}):
            return html.unescape(str(v)).strip()
    return None


def _fill(obj: Any, query: str, city: str) -> Any:
    if isinstance(obj, str):
        return obj.replace("{query}", query).replace("{city}", city)
    if isinstance(obj, dict):
        return {k: _fill(v, query, city) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_fill(v, query, city) for v in obj]
    return obj


def _query(item: LineItem) -> str:
    return " ".join(x for x in (item.brand, item.name, item.variety_or_spec) if x)


def _role(text: str | None) -> str:
    t = (text or "").lower()
    for role in ("manufacturer", "wholesaler", "trader", "retailer"):
        if role in t:
            return role
    if any(w in t for w in ("dealer", "distributor", "supplier", "exporter")):
        return "trader"
    return "unknown"


def _split_price(raw: str) -> tuple[float, str | None] | None:
    """'₹ 72/Kilogram' -> (72.0, 'kg'). Returns None when there is no number."""
    m = re.search(r"(\d[\d,]*(?:\.\d+)?)\s*(?:/|per)?\s*([A-Za-z ]+)?", raw)
    if not m:
        return None
    try:
        amount = float(m.group(1).replace(",", ""))
    except ValueError:
        return None
    word = (m.group(2) or "").strip().lower()
    unit = UNIT_WORDS.get(word) or UNIT_WORDS.get(word.split(" ")[0] if word else "")
    return amount, unit


def _run_actor(query: str, city: str) -> list[dict[str, Any]]:
    """Run the actor and return its rows. Cached, so the same search costs nothing twice."""
    actor = settings.apify_actor_id.replace("/", "~")
    raw_key = f"{actor}|{query.lower()}|{city.lower()}"
    hit = cache.get_json("apify", raw_key)
    if isinstance(hit, list):
        return hit

    body = _fill(json.loads(settings.apify_input_template), query, city)
    url = f"https://api.apify.com/v2/acts/{actor}/run-sync-get-dataset-items"
    try:
        r = httpx.post(
            url,
            params={"limit": settings.apify_max_results, "timeout": 120},
            headers={"Authorization": f"Bearer {settings.apify_token}"},
            json=body,
            timeout=150,
        )
        r.raise_for_status()
        rows = r.json()
    except (httpx.HTTPError, ValueError) as e:
        print(f"[apify failed] {type(e).__name__}")
        return []  # failures are not cached

    if not isinstance(rows, list):
        return []
    rows = [x for x in rows if isinstance(x, dict)][: settings.apify_max_results]
    cache.set_json("apify", raw_key, rows, settings.search_cache_hours * 3600)
    return rows


def row_to_candidate(row: dict[str, Any], item: LineItem, n: int) -> SupplierCandidate | None:
    title = _first(row, "title") or item.name
    link = _first(row, "url") or "https://dir.indiamart.com/"
    if not link.startswith(("http://", "https://")):
        return None

    rating = None
    try:
        rating = float(_first(row, "rating") or "")
    except ValueError:
        pass
    rcount = None
    try:
        rcount = int(float(_first(row, "rating_count") or ""))
    except ValueError:
        pass

    c = SupplierCandidate(
        item_name=item.name,
        title=title,
        link=f"{link}#p{n}",  # unique per row, ignored by browsers
        domain="indiamart.com",
        snippet=None,
        origin="apify",
        kind="directory",
        company=(_first(row, "company") or "")[:120] or None,
        company_city=(_first(row, "city") or "")[:60] or None,
        role=_role(_first(row, "role")),
        rating=rating,
        rating_count=rcount,
    )
    moq = _first(row, "min_order")
    if moq:
        c.details = SupplierDetails(min_order=moq[:60])

    price_raw = _first(row, "price")
    if price_raw:
        sp = _split_price(price_raw)
        if sp:
            amount, unit = sp
            unit = unit or UNIT_WORDS.get((_first(row, "unit") or "").lower())
            c.price_text = f"₹ {amount:g} / {unit}" if unit else f"₹ {amount:g}"
            parsed = parse_price(c, item.base_unit)
            if parsed and (not item.base_unit or parsed[1] == item.base_unit):
                c.price_per_base, c.price_base_unit = parsed
    return c


@traced(
    name="apify_indiamart",
    run_type="tool",
    process_inputs=lambda i: {
        "item": getattr(i.get("item"), "name", None),
        "city": i.get("city"),
    },
    process_outputs=lambda o: {"rows": len(o) if isinstance(o, list) else None},
)
def fetch_indiamart(item: LineItem, city: str) -> list[SupplierCandidate]:
    if not settings.apify_enabled:
        return []
    rows = _run_actor(_query(item), city)
    out: list[SupplierCandidate] = []
    for n, row in enumerate(rows, 1):
        c = row_to_candidate(row, item, n)
        if c:
            out.append(c)
    return out