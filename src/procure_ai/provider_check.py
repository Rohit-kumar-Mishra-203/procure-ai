import sys

from procure_ai.models.schemas import LineItem
from procure_ai.providers.indiamart import (
    FIELDS,
    _first,
    _query,
    _run_actor,
    row_to_candidate,
)

sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]

name = sys.argv[1] if len(sys.argv) > 1 else "ceiling fan"
brand = sys.argv[2] if len(sys.argv) > 2 else None
city = sys.argv[3] if len(sys.argv) > 3 else "Bhilwara"

item = LineItem(name=name, brand=brand, unit="pcs", quantity=10, base_unit="pcs", base_quantity=10)
rows = _run_actor(_query(item), city)
print(f"{len(rows)} rows from the actor")
if rows:
    print("Actor fields:", ", ".join(rows[0].keys()))
    print("Unmapped logical fields:", [k for k in FIELDS if _first(rows[0], k) is None])

priced = 0
for n, row in enumerate(rows, 1):
    c = row_to_candidate(row, item, n)
    if not c:
        continue
    if c.price_per_base is not None:
        priced += 1
    print(
        f"{n}. {c.company} | {c.company_city} | {c.role} | "
        f"{c.price_per_base}/{c.price_base_unit} | raw='{c.price_text}' | {c.title[:40]}"
    )
print(f"\nPriced rows: {priced}/{len(rows)}")