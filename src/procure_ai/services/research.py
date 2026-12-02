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
from procure_ai.services.enrich import enrich
from procure_ai.services.filtering import clean, price_type
from procure_ai.services.llm_price import fill_prices
from procure_ai.services.pricing import pack_size, parse_price
from procure_ai.services.ranking import assess
from procure_ai.services.search import search_item

PRICE_TYPES = ("wholesale", "supplier", "directory quote", "retail")
MIN_ROWS_PER_TYPE = 3  # need this many priced rows before using a per-type reference
SMALL_PACK_RATIO = 0.2  # a pack under 20% of the quantity needed is a "small pack"

# how much each seller type is worth, per category
TYPE_POINTS: dict[str, dict[str, int]] = {
    "packed": {"retail": 18, "supplier": 18, "wholesale": 18, "directory quote": 8},
    "loose": {"wholesale": 20, "supplier": 18, "directory quote": 12, "retail": 8},
    "industrial": {"directory quote": 16, "supplier": 18, "wholesale": 18, "retail": 10},
    "other": {"wholesale": 20, "supplier": 18, "directory quote": 12, "retail": 10},
}
CONF_RANK = {"firm": 0, "indicative": 1, "quote": 2}


def confidence_of(status: str, ptype: str, has_price: bool) -> str:
    """firm = priced listing from a seller; indicative = directory rate; quote = ask."""
    if status != "ok" or not has_price:
        return "quote"
    return "indicative" if ptype == "directory quote" else "firm"


def score_supplier(
    c: SupplierCandidate,
    ptype: str,
    status: str,
    ref: float | None,
    city: str,
    category: str = "other",
) -> tuple[float, list[str], list[str]]:
    reasons: list[str] = []
    warnings: list[str] = []
    score = 0.0

    # price: 0-50 points, best at 20% below the typical price for its own type
    if status == "ok" and c.price_per_base and ref:
        ratio = c.price_per_base / ref
        score += max(0.0, min(50.0, 50 * (1.6 - ratio) / 0.8))
        pct = abs(1 - ratio) * 100
        if pct < 3:
            reasons.append(f"In line with typical {ptype} price")
        else:
            reasons.append(
                f"{pct:.0f}% {'below' if ratio < 1 else 'above'} typical {ptype} price"
            )
    elif status == "outlier":
        warnings.append("Price looks unreliable, ask the supplier for a quote")
    elif status == "no price":
        warnings.append("No price found, ask the supplier for a quote")

    # seller type: 0-20 points, depends on the category
    score += TYPE_POINTS.get(category, TYPE_POINTS["other"]).get(ptype, 0)
    if ptype == "directory quote":
        warnings.append("Directory listing, price is indicative")

    # Google Shopping redirect links cannot be ordered from directly
    if "google.com/search" in c.link:
        score -= 15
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
                score -= 10
                warnings.append(f"Confirm delivery to {city}: {d.delivery_terms}")

    return max(0.0, min(100.0, score)), reasons, warnings


def research_item(item: LineItem, city: str, enrich_top: int = 8) -> ItemReport:
    raw = search_item(item, city)
    good = clean(
        raw, item.name, city, item.variety_or_spec, item.category, item.brand
    )

    for c in good:
        parsed = parse_price(c, item.base_unit)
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

    # typical price per type, computed BEFORE scoring
    type_vals: dict[str, list[float]] = {}
    for c in good:
        if status[c.link] == "ok" and c.price_per_base:
            type_vals.setdefault(price_type(c), []).append(c.price_per_base)
    typical_by_type = {
        t: round(median(v), 2) for t, v in type_vals.items() if t in PRICE_TYPES
    }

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

        # compare with its own type when it has enough rows, else the overall median
        if len(type_vals.get(ptype, [])) >= MIN_ROWS_PER_TYPE:
            ref = typical_by_type.get(ptype)
        else:
            ref = med

        score, reasons, warnings = score_supplier(c, ptype, s, ref, city, item.category)
        usable = s == "ok" and c.price_per_base is not None
        price = round(c.price_per_base, 2) if usable and c.price_per_base else None
        est_total = (
            round(c.price_per_base * item.base_quantity)
            if usable and c.price_per_base and item.base_quantity
            else None
        )
        confidence = confidence_of(s, ptype, price is not None)

        # a 1 kg retail pack is not what a buyer of 50 kg will pay
        pk = pack_size(c)
        small_pack = bool(
            usable
            and pk
            and item.base_quantity
            and pk[1] == item.base_unit
            and pk[0] < SMALL_PACK_RATIO * item.base_quantity
        )
        if small_pack and pk:
            score = max(0.0, score - 6)
            warnings.append(
                f"Small pack ({pk[0]:g} {pk[1]}). For {item.base_quantity:g} "
                f"{item.base_unit} ask for a bulk quote"
            )
            if confidence == "firm":
                confidence = "indicative"

        suppliers.append(
            RankedSupplier(
                domain=c.domain,
                title=c.title,
                link=c.link,
                price_type=ptype,
                price_status=s,
                confidence=confidence,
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

    # priced listings first, then indicative rates, then "get quote"
    suppliers.sort(key=lambda s: (CONF_RANK[s.confidence], -s.score))

    def _in_stock(s: RankedSupplier) -> bool:
        return "Out of stock" not in s.warnings

    firm = [s for s in suppliers if s.confidence == "firm" and _in_stock(s)]
    direct = [s for s in firm if "google.com/search" not in s.link]
    best = (direct or firm or [None])[0]

    return ItemReport(
        item=item,
        city=city,
        typical_price=round(med, 2) if med else None,
        typical_by_type=typical_by_type,
        benchmark_range=(round(min(bench), 1), round(max(bench), 1)) if bench else None,
        best_pick_link=best.link if best else None,
        suppliers=suppliers[:15],
    )


def run_research_items(
    items: list[LineItem],
    city: str,
    assumptions: list[str] | None = None,
    questions: list[str] | None = None,
    enrich_top: int = 8,
) -> ResearchReport:
    """Research items that are already extracted and confirmed by the user."""
    return ResearchReport(
        city=city,
        generated_at=datetime.now(UTC).isoformat(timespec="seconds"),
        assumptions=assumptions or [],
        questions=questions or [],
        items=[research_item(i, city, enrich_top) for i in items],
    )


def run_research(text: str, city: str, enrich_top: int = 8) -> ResearchReport:
    """Extract from free text, then research. Used by run_report and older jobs."""
    extraction = extract_items(text)
    return run_research_items(
        extraction.items, city, extraction.assumptions, extraction.questions, enrich_top
    )