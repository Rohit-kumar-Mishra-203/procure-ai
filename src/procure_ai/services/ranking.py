from statistics import median

from procure_ai.models.schemas import SupplierCandidate
from procure_ai.services.filtering import price_type

NO_PARSE_DOMAINS = ("justdial.com",)  # list pages, never a real price

LOW = 0.5  # below half the typical price is not credible
HIGH = 1.8  # above 1.8x typical is not credible for bulk/wholesale rows
HIGH_RETAIL = 3.0  # retail packs (1 kg, 5 L) are legitimately pricier per unit
MAX_PASSES = 4
MIN_POOL_TO_TRIM = 3


def _prices(cands: list[SupplierCandidate]) -> list[float]:
    return [c.price_per_base for c in cands if c.price_per_base is not None]


def assess(
    cands: list[SupplierCandidate], base_unit: str | None
) -> tuple[float | None, dict[str, str]]:
    """Label every candidate and compute a trimmed median.

    Returns (median, status_by_link). Status is one of:
    ok, outlier, no price, unit mismatch, benchmark.
    """
    status: dict[str, str] = {}
    pool: list[SupplierCandidate] = []

    for c in cands:
        if c.price_per_base is None:
            status[c.link] = "no price"
        elif c.kind == "price_info":
            status[c.link] = "benchmark"
        elif any(c.domain.endswith(d) for d in NO_PARSE_DOMAINS):
            c.price_per_base = None
            status[c.link] = "no price"
        elif c.price_base_unit != base_unit:
            status[c.link] = "unit mismatch"
        else:
            pool.append(c)

    if not pool:
        return None, status

    # repeatedly drop implausible prices and re-centre until the set is stable
    trusted = list(pool)
    if len(pool) >= MIN_POOL_TO_TRIM:
        for _ in range(MAX_PASSES):
            m = median(_prices(trusted))
            kept = [
                c
                for c in trusted
                if c.price_per_base is not None
                and m * LOW
                <= c.price_per_base
                <= m * (HIGH_RETAIL if price_type(c) == "retail" else HIGH)
            ]
            if not kept or len(kept) == len(trusted):
                break
            trusted = kept

    trusted_ids = {id(c) for c in trusted}
    for c in pool:
        status[c.link] = "ok" if id(c) in trusted_ids else "outlier"

    return median(_prices(trusted)), status