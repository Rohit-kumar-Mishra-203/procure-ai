from urllib.parse import urlparse

import httpx

from procure_ai import cache
from procure_ai.config import settings
from procure_ai.models.schemas import LineItem, SupplierCandidate
from procure_ai.observability import traced
from procure_ai.usage import record_serper

SERPER_URL = "https://google.serper.dev"
HEADERS = {"X-API-KEY": settings.serper_api_key, "Content-Type": "application/json"}


def build_queries(item: LineItem, city: str) -> list[str]:
    """Wholesale and manufacturer queries only. No shopping (retail) search."""
    brand = f"{item.brand} " if item.brand else ""
    spec = f" {item.variety_or_spec}" if item.variety_or_spec else ""
    base = f"{brand}{item.name}{spec}".strip()

    queries = [
        f"{base} wholesale price {city}",
        f"{base} price {city} site:indiamart.com",
        f"{base} price {city} site:tradeindia.com",
        f"{base} manufacturer supplier {city}",
        f"{base} dealer distributor {city} price",
    ]
    if item.category == "loose":
        queries.append(f"{base} mandi bhav {city}")
    return queries


def _domain(url: str) -> str:
    return urlparse(url).netloc.lower().removeprefix("www.")


def _post(client: httpx.Client, endpoint: str, query: str) -> dict:
    raw = f"{endpoint}|{query.strip().lower()}"
    hit = cache.get_json("serper", raw)
    if isinstance(hit, dict):
        return hit  # cached: no Serper credit used

    r = client.post(
        f"{SERPER_URL}/{endpoint}",
        headers=HEADERS,
        json={"q": query, "gl": "in", "hl": "en", "num": 10},
        timeout=20,
    )
    record_serper()
    r.raise_for_status()
    data = r.json()
    cache.set_json("serper", raw, data, settings.search_cache_hours * 3600)
    return data


def _snippet(o: dict) -> str | None:
    parts = [o.get("snippet") or ""]
    attrs = o.get("attributes")
    if isinstance(attrs, dict):
        parts.append(" ".join(f"{k}: {v}" for k, v in attrs.items()))
    text = " ".join(p for p in parts if p).strip()
    return text or None


@traced(
    name="serper_search",
    run_type="tool",
    process_inputs=lambda i: {
        "item": getattr(i.get("item"), "name", None),
        "city": i.get("city"),
    },
    process_outputs=lambda o: {"results": len(o) if isinstance(o, list) else None},
)
def search_item(item: LineItem, city: str) -> list[SupplierCandidate]:
    candidates: list[SupplierCandidate] = []
    with httpx.Client() as client:
        for q in build_queries(item, city):
            try:
                for o in _post(client, "search", q).get("organic", []):
                    link = o.get("link")
                    if not link:
                        continue
                    candidates.append(
                        SupplierCandidate(
                            item_name=item.name,
                            title=o.get("title", ""),
                            link=link,
                            domain=_domain(link),
                            snippet=_snippet(o),
                            origin="organic",
                        )
                    )
            except httpx.HTTPError as e:
                print(f"[search failed] {e}")
    return dedupe(candidates)


def dedupe(items: list[SupplierCandidate]) -> list[SupplierCandidate]:
    seen: dict[str, SupplierCandidate] = {}
    for c in items:
        seen.setdefault(c.link, c)
    return list(seen.values())