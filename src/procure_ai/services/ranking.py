from statistics import median

from procure_ai.models.schemas import SupplierCandidate

NO_PARSE_DOMAINS = ("justdial.com",)  # list pages, never a real price


def assess(cands: list[SupplierCandidate], base_unit: str | None):
    """Label every candidate and compute a trimmed median. Returns (median, status_by_link)."""
    status: dict[str, str] = {}

    pool = []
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

    # pass 1: rough median, then drop wild values; pass 2: trusted median
    m1 = median(c.price_per_base for c in pool)
    trusted = [c for c in pool if m1 * 0.4 <= c.price_per_base <= m1 * 2.5]
    for c in pool:
        status[c.link] = "ok" if c in trusted else "outlier"

    m2 = median(c.price_per_base for c in trusted) if trusted else None
    return m2, status