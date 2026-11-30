import sys
from statistics import median
from procure_ai.services.llm_price import fill_prices

from procure_ai.agents.extractor import extract_items
from procure_ai.services.filtering import clean, price_type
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
        print(f"LLM filled {fill_prices(good)} extra prices")

    # median uses real sellers only, never mandi/news benchmarks
    comparable = [
        c.price_per_base
        for c in good
        if c.price_per_base
        and c.price_base_unit == item.base_unit
        and c.kind in ("seller", "directory")
    ]
    med = median(comparable) if comparable else None

    bench = [
        c.price_per_base
        for c in good
        if c.price_per_base
        and c.price_base_unit == item.base_unit
        and c.kind == "price_info"
    ]

    print(f"\n=== {item.name} ({item.quantity} {item.unit}) in {city} ===")
    print(
        f"{len(raw)} raw -> {len(good)} kept | "
        f"priced sellers: {len(comparable)} | "
        f"median: {med if med is None else round(med, 2)}"
    )
    if bench:
        print(f"benchmark (mandi/news) range: {min(bench):.1f}-{max(bench):.1f} per {item.base_unit}")
    else:
        print("no benchmark found")

    for c in sorted(good, key=lambda x: (x.kind, x.price_per_base or 1e9)):
        if c.price_per_base:
            total = (
                f"{c.price_per_base * item.base_quantity:,.0f}"
                if item.base_quantity
                else "?"
            )
            flag = ""
            if (
                med
                and c.kind == "seller"
                and not (med * 0.4 <= c.price_per_base <= med * 2.5)
            ):
                flag = "  <-- OUTLIER?"
            price = f"{c.price_per_base:8.2f}/{c.price_base_unit} ~ {total} total{flag}"
        else:
            price = "no price parsed"
        print(f"[{price_type(c):15}] {price:<48} | {c.domain} | {c.title[:40]}")