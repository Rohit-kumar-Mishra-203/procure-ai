import sys

from procure_ai.agents.extractor import extract_items
from procure_ai.services.search import search_item

text = sys.argv[1] if len(sys.argv) > 1 else "10 kg potato"
city = sys.argv[2] if len(sys.argv) > 2 else "Jaipur"

result = extract_items(text)
for item in result.items:
    print(f"\n=== {item.name} ({item.quantity} {item.unit}) in {city} ===")
    for c in search_item(item, city):
        price = c.price_text or "-"
        print(f"[{c.origin:8}] {price:>10} | {c.domain} | {c.title[:60]}")