UNIT_MAP = {
    # weight -> kg
    "kg": ("kg", 1), "kgs": ("kg", 1), "kilogram": ("kg", 1), "kilograms": ("kg", 1),
    "g": ("kg", 0.001), "gm": ("kg", 0.001), "gram": ("kg", 0.001), "grams": ("kg", 0.001),
    "quintal": ("kg", 100), "qtl": ("kg", 100),
    "ton": ("kg", 1000), "tonne": ("kg", 1000), "mt": ("kg", 1000),
    # volume -> l
    "l": ("l", 1), "ltr": ("l", 1), "litre": ("l", 1), "liter": ("l", 1),
    "ml": ("l", 0.001),
    # count -> pcs
    "pcs": ("pcs", 1), "pc": ("pcs", 1), "piece": ("pcs", 1), "pieces": ("pcs", 1),
    "nos": ("pcs", 1), "unit": ("pcs", 1), "units": ("pcs", 1),
    "dozen": ("pcs", 12),
    "bag": ("pcs", 1), "bags": ("pcs", 1), "tin": ("pcs", 1), "can": ("pcs", 1),
    "bottle": ("pcs", 1), "box": ("pcs", 1), "packet": ("pcs", 1),
}


def normalize(quantity: float | None, unit: str | None):
    if quantity is None or not unit:
        return None, None
    key = unit.strip().lower().rstrip(".")
    if key not in UNIT_MAP:
        return None, None
    base_unit, factor = UNIT_MAP[key]
    return quantity * factor, base_unit