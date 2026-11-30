import re

from procure_ai.models.schemas import SupplierCandidate
from procure_ai.services.units import UNIT_MAP

UNITS = "kgs|kg|quintal|qtl|tonne|ton|ltr|litre|liter|l|ml|gm|g|pcs|pc|piece|dozen"
NUM = r"\d[\d,]*(?:\.\d+)?"  # must start with a digit

# "₹ 12/kg", "Rs 25/Kg", "Rs.25", "₹800 per quintal", "₹1,150"
RUPEE_RE = re.compile(
    rf"(?:₹|\brs\b\.?|\binr\b)\s*({NUM})\s*(?:/|per)?\s*({UNITS})?\b", re.I
)
# "15.00 INR", "15 INR/kg"
INR_RE = re.compile(
    rf"\b({NUM})\s*inr\b\s*(?:/|per)?\s*({UNITS})?\b", re.I
)
# pack size in a title: "5 L", "10kg", "500 ml"
PACK_RE = re.compile(rf"\b({NUM})\s*({UNITS})\b", re.I)


def _to_number(s: str) -> float | None:
    try:
        return float(s.replace(",", "").strip("."))
    except ValueError:
        return None


def parse_price(c: SupplierCandidate) -> tuple[float, str] | None:
    """Return (price per base unit, base unit) or None if it can't be determined."""
    text = c.price_text or f"{c.title} {c.snippet or ''}"
    m = RUPEE_RE.search(text) or INR_RE.search(text)
    if not m:
        return None

    amount = _to_number(m.group(1))
    if amount is None or amount <= 0:
        return None
    unit = (m.group(2) or "").lower()

    if unit and unit in UNIT_MAP:
        # price is quoted per unit, e.g. ₹800/quintal
        base_unit, factor = UNIT_MAP[unit]
        return amount / factor, base_unit

    # price is for a whole pack, so read the pack size from the title
    p = PACK_RE.search(c.title)
    if p and p.group(2).lower() in UNIT_MAP:
        qty = _to_number(p.group(1))
        base_unit, factor = UNIT_MAP[p.group(2).lower()]
        if qty:
            base_qty = qty * factor
            if base_qty > 0:
                return amount / base_qty, base_unit

    return None  # honest "unknown" beats a wrong number