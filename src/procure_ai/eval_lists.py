import csv
import json
import sys
from pathlib import Path

from procure_ai.agents.extractor import extract_items
from procure_ai.services.research import research_item

CASES = Path("eval/cases.json")
OUT = Path("eval/results.csv")
TOP = 5  # suppliers per item to review

FIELDS = [
    "case", "city", "item", "category", "rank", "domain", "confidence", "price_type",
    "price", "unit", "est_total", "warnings", "link",
    "REVIEW_verdict (good/wrong_product/wrong_price/wrong_city)", "REVIEW_real_price",
]


def main() -> None:
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else len(cases)
    OUT.parent.mkdir(exist_ok=True)

    stats = {"items": 0, "no_suppliers": 0, "has_firm": 0, "has_any_price": 0}
    with OUT.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for n, case in enumerate(cases[:limit], 1):
            city = case["city"]
            print(f"[{n}/{min(limit, len(cases))}] {case['text']} ({city})", flush=True)
            try:
                items = extract_items(case["text"]).items
            except Exception as e:
                print(f"   extraction failed: {e}")
                continue
            for item in items:
                try:
                    ir = research_item(item, city)
                except Exception as e:
                    print(f"   research failed for {item.name}: {e}")
                    continue
                stats["items"] += 1
                if not ir.suppliers:
                    stats["no_suppliers"] += 1
                if any(s.confidence == "firm" for s in ir.suppliers):
                    stats["has_firm"] += 1
                if any(s.price_per_base is not None for s in ir.suppliers):
                    stats["has_any_price"] += 1
                for rank, s in enumerate(ir.suppliers[:TOP], 1):
                    w.writerow({
                        "case": n, "city": city, "item": item.name, "category": item.category,
                        "rank": rank, "domain": s.domain, "confidence": s.confidence,
                        "price_type": s.price_type, "price": s.price_per_base,
                        "unit": s.base_unit, "est_total": s.est_total,
                        "warnings": " | ".join(s.warnings), "link": s.link,
                    })

    t = max(stats["items"], 1)
    print("\n=== Summary ===")
    print(f"items researched      : {stats['items']}")
    print(f"no suppliers at all   : {stats['no_suppliers']} ({100 * stats['no_suppliers'] // t}%)")
    print(f"at least 1 listed price: {stats['has_firm']} ({100 * stats['has_firm'] // t}%)")
    print(f"at least 1 any price  : {stats['has_any_price']} ({100 * stats['has_any_price'] // t}%)")
    print(f"\nReview file: {OUT}")


if __name__ == "__main__":
    main()