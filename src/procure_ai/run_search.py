import sys

from procure_ai.agents.extractor import extract_items
from procure_ai.services.enrich import enrich
from procure_ai.services.filtering import clean, price_type
from procure_ai.services.llm_price import fill_prices
from procure_ai.services.pricing import parse_price
from procure_ai.services.ranking import assess
from procure_ai.services.search import search_item

text = sys.argv[1] if len(sys.argv) > 1 else "10 kg potato"
city = sys.argv[2] if len(sys.argv) > 2 else "Jaipur"

result = extract_items(text)
for item in result.items:
    raw = search_item(item, city)
    good = clean(raw, item.name, city, item.variety_or_spec)

    # 1) free regex price pass
    for c in good:
        parsed = parse_price(c)
        if parsed:
            c.price_per_base, c.price_base_unit = parsed

    # 2) one LLM pass for the remaining rows
    filled = fill_prices(good)

    # 3) reliability labels and trimmed median
    med, status = assess(good, item.base_unit)
    from statistics import median as _m
    for label in ("wholesale", "directory quote", "retail"):
        vals = [c.price_per_base for c in good
                if status[c.link] == "ok" and price_type(c) == label]
        if vals:
            print(f"{label:16}: median {_m(vals):.1f}/{item.base_unit} ({len(vals)} rows)")

    bench = [
        c.price_per_base
        for c in good
        if c.price_per_base
        and c.kind == "price_info"
        and c.price_base_unit == item.base_unit
    ]
    ok = [c for c in good if status[c.link] == "ok"]

    print(f"\n=== {item.name} ({item.quantity} {item.unit}) in {city} ===")
    print(
        f"{len(raw)} raw -> {len(good)} kept | "
        f"LLM filled {filled} | trusted prices: {len(ok)}"
    )
    if med and item.base_quantity:
        print(
            f"typical price: {med:.2f}/{item.base_unit} "
            f"-> about {med * item.base_quantity:,.0f} for your quantity"
        )
    if bench:
        print(f"mandi benchmark: {min(bench):.1f}-{max(bench):.1f} per {item.base_unit}")

    order = {"ok": 0, "outlier": 1, "unit mismatch": 2, "benchmark": 3, "no price": 4}
    for c in sorted(good, key=lambda x: (order[status[x.link]], x.price_per_base or 1e9)):
        s = status[c.link]
        if c.price_per_base and s in ("ok", "outlier", "benchmark"):
            total = (
                f"{c.price_per_base * item.base_quantity:,.0f}"
                if item.base_quantity
                else "?"
            )
            price = f"{c.price_per_base:8.2f}/{c.price_base_unit} ~ {total}"
        else:
            price = "-"
        print(f"[{s:13}] [{price_type(c):15}] {price:<24} | {c.domain} | {c.title[:38]}")

    # 4) enrich the best direct sellers (never directories or marketplaces)
    targets = [
        c
        for c in sorted(
            good,
            key=lambda x: (status[x.link] != "ok", x.price_per_base or 1e9),
        )
        if c.kind == "seller"
    ][:8]

    print("\n--- Supplier details ---")
    for c in targets:
        c.details = enrich(c)
        d = c.details
        if d:
            print(
                f"{c.domain}\n"
                f"  link: {c.link}\n"
                f"  stock: {d.availability} | MOQ: {d.min_order}\n"
                f"  delivery: {d.delivery_terms}\n"
                f"  phone: {d.phone} | email: {d.email}"
            )
        else:
            print(f"{c.domain}: link only ({c.link})")