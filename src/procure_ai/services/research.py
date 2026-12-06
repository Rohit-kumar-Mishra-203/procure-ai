from datetime import UTC, datetime
from statistics import median

from procure_ai.agents.extractor import extract_items
from procure_ai.models.schemas import (
    ItemReport,
    LineItem,
    RankedSupplier,
    ResearchReport,
    SupplierCandidate,
)
from procure_ai.observability import traced
from procure_ai.providers.indiamart import fetch_indiamart
from procure_ai.services.enrich import enrich
from procure_ai.services.filtering import clean, price_type
from procure_ai.services.offers import extract_offers
from procure_ai.services.pricing import parse_price
from procure_ai.services.ranking import assess
from procure_ai.services.search import search_item

PRICE_TYPES = ("wholesale", "supplier", "directory quote")
TYPE_POINTS = {"wholesale": 20, "supplier": 18, "directory quote": 12}
ROLE_POINTS = {"manufacturer": 10, "wholesaler": 8, "trader": 5}
MAX_ROWS = 40


def confidence_of(status: str, ptype: str, has_price: bool) -> str:
    if status != "ok" or not has_price:
        return "quote"
    return "indicative" if ptype == "directory quote" else "firm"


def score_supplier(
    c: SupplierCandidate, ptype: str, status: str, ref: float | None, city: str
) -> tuple[float, list[str], list[str]]:
    reasons: list[str] = []
    warnings: list[str] = []
    score = float(TYPE_POINTS.get(ptype, 0))

    if status == "ok" and c.price_per_base and ref:
        ratio = c.price_per_base / ref
        pct = abs(1 - ratio) * 100
        if pct < 3:
            reasons.append("In line with the typical wholesale price")
        else:
            reasons.append(f"{pct:.0f}% {'below' if ratio < 1 else 'above'} typical wholesale price")
    elif status == "outlier":
        warnings.append("Price looks unreliable, ask the supplier for a quote")
    elif status == "no price":
        warnings.append("No price found, ask the supplier for a quote")

    if ptype == "directory quote":
        warnings.append("Directory listing, price is indicative. Confirm before ordering")

    if c.role in ROLE_POINTS:
        score += ROLE_POINTS[c.role]
        reasons.append(f"Listed as {c.role}")
    if c.company_city and city.lower() in c.company_city.lower():
        score += 5
        reasons.append(f"Based in {c.company_city}")

    d = c.details
    if d:
        avail = (d.availability or "").lower()
        if "out of stock" in avail or "unavailable" in avail:
            score -= 40
            warnings.append("Out of stock")
        elif avail:
            score += 6
            reasons.append(f"Availability: {d.availability}")
        if d.phone or d.email:
            score += 8
            reasons.append("Contact verified on the supplier page")
        if d.min_order:
            score += 4
        if d.delivery_terms:
            score += 4
            if city.lower() not in d.delivery_terms.lower():
                score -= 10
                warnings.append(f"Confirm delivery to {city}: {d.delivery_terms}")

    return max(0.0, min(100.0, score)), reasons, warnings


@traced(
    name="research_item",
    run_type="chain",
    process_inputs=lambda i: {
        "item": getattr(i.get("item"), "name", None),
        "city": i.get("city"),
    },
    process_outputs=lambda o: {
        "suppliers": len(getattr(o, "suppliers", []) or []),
        "typical_price": getattr(o, "typical_price", None),
    },
)
def research_item(item: LineItem, city: str, enrich_top: int = 8) -> ItemReport:
    raw = search_item(item, city)
    good = clean(raw, item.name, city, item.variety_or_spec, item.category, item.brand)
    good = [c for c in good if price_type(c) != "retail"]  # wholesale only

    reference = [c for c in good if c.kind == "price_info"]
    sources = [c for c in good if c.kind != "price_info"]
    for c in reference:
        parsed = parse_price(c, item.base_unit)
        if parsed:
            c.price_per_base, c.price_base_unit = parsed

    # IndiaMART sellers and rates from the data provider (if configured)
    provider_rows = clean(
        fetch_indiamart(item, city),
        item.name, city, item.variety_or_spec, item.category, item.brand,
    )

    # everything the Google results show, one row per offer
    offers, used_links = extract_offers(sources, item)
    leftovers = [c for c in sources if c.link not in used_links]
    for c in leftovers:
        parsed = parse_price(c, item.base_unit)
        if parsed:
            c.price_per_base, c.price_base_unit = parsed

    rows = provider_rows + offers + leftovers + reference
    med, status = assess(rows, item.base_unit)

    targets = sorted(
        (c for c in rows if c.kind == "seller" and status[c.link] in ("ok", "no price")),
        key=lambda x: (status[x.link] != "ok", x.price_per_base or 1e9),
    )[:enrich_top]
    for c in targets:
        c.details = enrich(c) or c.details

    type_vals: dict[str, list[float]] = {}
    for c in rows:
        if status[c.link] == "ok" and c.price_per_base and c.kind != "price_info":
            type_vals.setdefault(price_type(c), []).append(c.price_per_base)
    typical_by_type = {
        t: round(median(v), 2) for t, v in type_vals.items() if t in PRICE_TYPES
    }
    bench = [
        c.price_per_base
        for c in reference
        if c.price_per_base and c.price_base_unit == item.base_unit
    ]

    suppliers: list[RankedSupplier] = []
    seen: set[tuple[str, float | None]] = set()
    for c in rows:
        if c.kind == "price_info":
            continue
        # the same seller and price can come from both the provider and Google
        key = (
            (c.company or c.domain).lower(),
            round(c.price_per_base, 2) if c.price_per_base else None,
        )
        if c.price_per_base and key in seen:
            continue
        seen.add(key)

        ptype = price_type(c)
        s = status[c.link]
        score, reasons, warnings = score_supplier(c, ptype, s, med, city)
        usable = s == "ok" and c.price_per_base is not None
        price = round(c.price_per_base, 2) if usable and c.price_per_base else None
        est_total = (
            round(c.price_per_base * item.base_quantity)
            if usable and c.price_per_base and item.base_quantity
            else None
        )
        suppliers.append(
            RankedSupplier(
                domain=c.domain,
                title=c.title,
                link=c.link,
                price_type=ptype,
                price_status=s,
                confidence=confidence_of(s, ptype, price is not None),
                company=c.company,
                company_city=c.company_city,
                role=c.role,
                price_per_base=price,
                base_unit=c.price_base_unit if usable else None,
                est_total=est_total,
                rating=c.rating,
                rating_count=c.rating_count,
                score=round(score, 1),
                reasons=reasons,
                warnings=warnings,
                details=c.details,
            )
        )

    # cheapest wholesale price first; rows without a price go last
    suppliers.sort(
        key=lambda s: (
            0 if s.price_per_base is not None else 1,
            s.price_per_base or 0.0,
            -s.score,
        )
    )
    in_stock = [
        s for s in suppliers if s.price_per_base is not None and "Out of stock" not in s.warnings
    ]

    return ItemReport(
        item=item,
        city=city,
        typical_price=round(med, 2) if med else None,
        typical_by_type=typical_by_type,
        benchmark_range=(round(min(bench), 1), round(max(bench), 1)) if bench else None,
        best_pick_link=in_stock[0].link if in_stock else None,
        suppliers=suppliers[:MAX_ROWS],
    )


def run_research_items(
    items: list[LineItem],
    city: str,
    assumptions: list[str] | None = None,
    questions: list[str] | None = None,
    enrich_top: int = 8,
) -> ResearchReport:
    return ResearchReport(
        city=city,
        generated_at=datetime.now(UTC).isoformat(timespec="seconds"),
        assumptions=assumptions or [],
        questions=questions or [],
        items=[research_item(i, city, enrich_top) for i in items],
    )


def run_research(text: str, city: str, enrich_top: int = 8) -> ResearchReport:
    extraction = extract_items(text)
    return run_research_items(
        extraction.items, city, extraction.assumptions, extraction.questions, enrich_top
    )