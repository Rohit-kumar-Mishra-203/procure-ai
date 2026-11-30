from datetime import datetime, timezone
from statistics import median

from procure_ai.agents.extractor import extract_items
from procure_ai.models.schemas import (
    ItemReport,
    LineItem,
    RankedSupplier,
    ResearchReport,
    SupplierCandidate,
)
from procure_ai.services.enrich import enrich
from procure_ai.services.filtering import clean, price_type
from procure_ai.services.llm_price import fill_prices
from procure_ai.services.pricing import parse_price
from procure_ai.services.ranking import assess
from procure_ai.services.search import search_item

TYPE_POINTS = {"wholesale": 20, "directory quote": 12, "retail": 10}


def score_supplier(
    c: SupplierCandidate, ptype: str, status: str, med: float | None, city: str
) -> tuple[float, list[str], list[str]]:
    reasons: list[str] = []
    warnings: list[str] = []
    score = 0.0

    # price: 0-50 points, best at 20% below typical, zero at 60% above
    if status == "ok" and c.price_per_base and med:
        ratio = c.price_per_base / med
        score += max(0.0, min(50.0, 50 * (1.6 - ratio) / 0.8))
        pct = abs(1 - ratio) * 100
        reasons.append(f"{pct:.0f}% {'below' if ratio < 1 else 'above'} typical price")
    elif status == "outlier":
        warnings.append("Price looks unreliable, excluded from ranking")
    elif status == "no price":
        warnings.append("No price found, ask the supplier for a quote")

    # seller type: 0-20 points
    score += TYPE_POINTS.get(ptype, 0)
    if ptype == "directory quote":
        warnings.append("Directory listing, price is indicative")
    if ptype == "retail":
        warnings.append("Retail pack pricing, a bulk quote may be lower")
    if "google.com/search" in c.link:
        warnings.append("Google Shopping link, open it to see the seller")

    # reviews: 8 points
    if c.rating and c.rating >= 4 and (c.rating_count or 0) >= 50:
        score += 8
        reasons.append(f"Rated {c.rating} ({c.rating_count} reviews)")

    # page details: up to 22 points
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
                warnings.append(f"Confirm delivery to {city}: {d.delivery_terms}")

    return max(0.0, min(100.0, score)), reasons, warnings


def research_item(item: LineItem, city: str, enrich_top: int = 8) -> ItemReport:
    raw = search_item(item, city)
    good = clean(raw, item.name, city, item.variety_or_spec)

    for c in good:
        parsed = parse_price(c)
        if parsed:
            c.price_per_base, c.price_base_unit = parsed
    fill_prices(good)
    med, status = assess(good, item.base_unit)

    # fetch details only for the most promising direct sellers
    targets = sorted(
        (c for c in good if c.kind == "seller" and status[c.link] in ("ok", "no price")),
        key=lambda x: (status[x.link] != "ok", x.price_per_base or 1e9),
    )[:enrich_top]
    for c in targets:
        c.details = enrich(c)

    typical_by_type: dict[str, float] = {}
    for label in ("wholesale", "directory quote", "retail"):
        vals = [
            c.price_per_base
            for c in good
            if status[c.link] == "ok" and price_type(c) == label and c.price_per_base
        ]
        if vals:
            typical_by_type[label] = round(median(vals), 2)

    bench = [
        c.price_per_base
        for c in good
        if c.kind == "price_info"
        and c.price_per_base
        and c.price_base_unit == item.base_unit
    ]

    suppliers: list[RankedSupplier] = []
    for c in good:
        if c.kind == "price_info":
            continue
        ptype = price_type(c)
        s = status[c.link]
        score, reasons, warnings = score_supplier(c, ptype, s, med, city)
        usable = s == "ok" and c.price_per_base is not None
        suppliers.append(
            RankedSupplier(
                domain=c.domain,
                title=c.title,
                link=c.link,
                price_type=ptype,
                price_status=s,
                price_per_base=round(c.price_per_base, 2) if usable and c.price_per_base else None,
                base_unit=c.price_base_unit if usable else None,
                est_total=round(c.price_per_base * item.base_quantity)
                if usable and c.price_per_base and item.base_quantity
                else None,
                rating=c.rating,
                rating_count=c.rating_count,
                score=round(score, 1),
                reasons=reasons,
                warnings=warnings,
                details=c.details,
            )
        )
    suppliers.sort(key=lambda s: -s.score)

    return ItemReport(
        item=item,
        city=city,
        typical_price=round(med, 2) if med else None,
        typical_by_type=typical_by_type,
        benchmark_range=(round(min(bench), 1), round(max(bench), 1)) if bench else None,
        suppliers=suppliers[:15],
    )


def run_research(text: str, city: str, enrich_top: int = 8) -> ResearchReport:
    extraction = extract_items(text)
    return ResearchReport(
        city=city,
        generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        assumptions=extraction.assumptions,
        questions=extraction.questions,
        items=[research_item(i, city, enrich_top) for i in extraction.items],
    )