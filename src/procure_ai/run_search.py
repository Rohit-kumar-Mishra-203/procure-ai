import sys
from statistics import median

from procure_ai.agents.extractor import extract_items
from procure_ai.services.filtering import clean
from procure_ai.services.pricing import parse_price
from procure_ai.services.search import search_item

text = sys.argv[1] if len(sys.argv) > 1 else "10 kg potato"
city = sys.argv[2] if len(sys.argv) > 2 else "Jaipur"

result = extract_items(text)
for item in result.items:
    raw = search_item(item, city)
    good = clean(raw, item.name, city, item.variety_or_spec)

    for c in good:
        parsed = parse_price(c)
        if parsed:
            c.price_per_base, c.price_base_unit = parsed

    comparable = [
        c.price_per_base for c in good
        if c.price_per_base and c.price_base_unit == item.base_unit and c.kind == "seller"
    ]
    med = median(comparable) if comparable else None

    print(f"\n=== {item.name} ({item.quantity} {item.unit}) in {city} ===")
    print(f"{len(raw)} raw -> {len(good)} kept | priced sellers: {len(comparable)} | median: {med}")
    for c in sorted(good, key=lambda x: (x.kind, x.price_per_base or 1e9)):
        if c.price_per_base:
            total = c.price_per_base * item.base_quantity if item.base_quantity else None
            flag = ""
            if med and not (med / 3 <= c.price_per_base <= med * 3):
                flag = "  <-- OUTLIER?"
            price = f"{c.price_per_base:8.2f}/{c.price_base_unit} ~ {total:,.0f} total{flag}"
        else:
            price = "no price parsed"
        print(f"[{c.kind:10}] {price:<45} | {c.domain} | {c.title[:45]}")