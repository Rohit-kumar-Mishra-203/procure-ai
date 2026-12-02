import re

from procure_ai.models.schemas import SupplierCandidate
from procure_ai.services.units import UNIT_MAP

UNITS = "kgs|kg|quintal|qtl|tonne|ton|ltr|litre|liter|l|ml|gm|g|pcs|pc|piece|dozen"
NUM = r"\d[\d,]*(?:\.\d+)?"  # must start with a digit

RUPEE_RE = re.compile(
    rf"(?:₹|\brs\b\.?|\binr\b)\s*({NUM})\s*(?:/|per)?\s*({UNITS})?\b", re.IGNORECASE
)
INR_RE = re.compile(
    rf"\b({NUM})\s*inr\b\s*(?:/|per)?\s*({UNITS})?\b", re.IGNORECASE
)
PACK_RE = re.compile(rf"\b({NUM})\s*({UNITS})\b", re.IGNORECASE)
UNIT_AFTER_RE = re.compile(rf"(?:/|\bper\b)\s*({UNITS})\b", re.IGNORECASE)
AMBIGUOUS_RE = re.compile(r"\+|\bcombo\b|\bpack of\b|\b\d+\s?x\s?\d", re.IGNORECASE)
MULTIPACK_RE = re.compile(r"\b(\d{1,4})\s*(?:pack|set)\b", re.IGNORECASE)


def _to_number(s: str) -> float | None:
    try:
        return float(s.replace(",", "").strip("."))
    except ValueError:
        return None


def pack_size(c: SupplierCandidate) -> tuple[float, str] | None:
    """Pack size named in the title, as (quantity in base unit, base unit)."""
    p = PACK_RE.search(c.title)
    if not p or p.group(2).lower() not in UNIT_MAP:
        return None
    qty = _to_number(p.group(1))
    if not qty:
        return None
    base_unit, factor = UNIT_MAP[p.group(2).lower()]
    return qty * factor, base_unit


def parse_price(
    c: SupplierCandidate, item_base_unit: str | None = None
) -> tuple[float, str] | None:
    """Return (price per base unit, base unit) or None if it can't be determined."""
    text = c.price_text or f"{c.title} {c.snippet or ''}"
    m = RUPEE_RE.search(text) or INR_RE.search(text)
    if not m:
        return None

    amount = _to_number(m.group(1))
    if amount is None or amount <= 0:
        return None

    unit = (m.group(2) or "").lower()
    if not unit:
        u = UNIT_AFTER_RE.match(text[m.end() : m.end() + 12].lstrip())
        unit = u.group(1).lower() if u else ""

    if unit and unit in UNIT_MAP:
        base_unit, factor = UNIT_MAP[unit]
        return amount / factor, base_unit

    # directories quote per unit; a pack size in their snippet is usually the
    # minimum order, not the price basis, so never infer from it
    if c.kind == "directory":
        return None

    if AMBIGUOUS_RE.search(c.title):
        return None

    p = PACK_RE.search(f"{c.title} {c.snippet or ''}")
    if p and p.group(2).lower() in UNIT_MAP:
        qty = _to_number(p.group(1))
        base_unit, factor = UNIT_MAP[p.group(2).lower()]
        if qty:
            base_qty = qty * factor
            if base_qty > 0:
                return amount / base_qty, base_unit

    # countable goods (phones, tools): a single listing price is the price of one piece,
    # unless the title says it is a multipack ("10 Pack")
    if item_base_unit == "pcs" and c.origin == "shopping":
        mp = MULTIPACK_RE.search(c.title)
        count = int(mp.group(1)) if mp else 1
        return amount / max(count, 1), "pcs"

    return None