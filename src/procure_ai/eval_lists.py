import csv
import json
import sys
from pathlib import Path

from procure_ai.agents.extractor import extract_items
from procure_ai.models.schemas import RankedSupplier
from procure_ai.services.research import research_item

# Windows redirects use cp1252, which cannot print the rupee sign
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]

CASES = Path("eval/cases.json")
OUT = Path("eval/results.csv")
BULK_TYPES = ("wholesale", "supplier", "directory quote")

FIELDS = [
    "case", "city", "item", "category", "group", "rank", "domain", "confidence",
    "price_type", "price", "unit", "est_total", "stock", "min_order", "delivery",
    "phone", "email", "warnings", "link",
    "REVIEW_verdict (good/wrong_product/wrong_price/wrong_city)", "REVIEW_real_price",
]


def _price(s: RankedSupplier) -> str:
    if s.price_per_base is None:
        return "no price (ask quote)"
    total = f" ~ Rs {s.est_total:,.0f} total" if s.est_total else ""
    return f"Rs {s.price_per_base:g}/{s.base_unit}{total}"


def _print_full(rank: int, s: RankedSupplier) -> None:
    d = s.details
    print(f"   {rank}. [{s.price_type}] [{s.confidence}] {_price(s)}")
    print(f"      {s.domain} | {s.title[:70]}")
    if d:
        bits = [
            f"stock: {d.availability}" if d.availability else "",
            f"min order: {d.min_order}" if d.min_order else "",
            f"delivery: {d.delivery_terms}" if d.delivery_terms else "",
            f"phone: {d.phone}" if d.phone else "",
            f"email: {d.email}" if d.email else "",
        ]
        line = " | ".join(b for b in bits if b)
        if line:
            print(f"      {line}")
    for w in s.warnings:
        print(f"      ! {w}")
    print(f"      {s.link}")


def _row(n: int, city: str, item, group: str, rank: int, s: RankedSupplier) -> dict:
    d = s.details
    return {
        "case": n, "city": city, "item": item.name, "category": item.category,
        "group": group, "rank": rank, "domain": s.domain, "confidence": s.confidence,
        "price_type": s.price_type, "price": s.price_per_base, "unit": s.base_unit,
        "est_total": s.est_total,
        "stock": d.availability if d else "", "min_order": d.min_order if d else "",
        "delivery": d.delivery_terms if d else "", "phone": d.phone if d else "",
        "email": d.email if d else "",
        "warnings": " | ".join(s.warnings), "link": s.link,
    }


def main() -> None:
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else len(cases)
    OUT.parent.mkdir(exist_ok=True)

    stats = {"items": 0, "no_suppliers": 0, "has_firm": 0, "has_any_price": 0, "has_bulk_price": 0}
    with OUT.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for n, case in enumerate(cases[:limit], 1):
            city = case["city"]
            print(f"\n##### [{n}] {case['text']} | {city}", flush=True)
            try:
                items = extract_items(case["text"]).items
            except Exception as e:  # noqa: BLE001 - one bad case must not stop the run
                print(f"   extraction failed: {e}")
                continue
            for item in items:
                print(
                    f"ITEM: {item.name} | brand={item.brand} | spec={item.variety_or_spec} "
                    f"| qty={item.quantity} {item.unit} | cat={item.category}"
                )
                try:
                    ir = research_item(item, city)
                except Exception as e:  # noqa: BLE001 - one bad item must not stop the run
                    print(f"   research failed for {item.name}: {e}")
                    continue
                stats["items"] += 1
                sups = ir.suppliers
                bulk = [s for s in sups if s.price_type in BULK_TYPES]
                if not sups:
                    stats["no_suppliers"] += 1
                    print("   (no suppliers found)")
                if any(s.confidence == "firm" for s in sups):
                    stats["has_firm"] += 1
                if any(s.price_per_base is not None for s in sups):
                    stats["has_any_price"] += 1
                if any(s.price_per_base is not None for s in bulk):
                    stats["has_bulk_price"] += 1
                if ir.benchmark_range:
                    print(f"   mandi reference: {ir.benchmark_range} per {item.base_unit}")
                if ir.typical_by_type:
                    print(f"   typical by type: {ir.typical_by_type}")

                print(f"\n   --- WHOLESALE / BULK ({len(bulk)}) ---")
                if not bulk:
                    print("   (none found)")
                for rank, s in enumerate(bulk, 1):
                    _print_full(rank, s)
                    w.writerow(_row(n, city, item, "bulk", rank, s))

                retail = [s for s in sups if s.price_type not in BULK_TYPES]
                print(f"\n   --- RETAIL / OTHER ({len(retail)}) ---")
                for rank, s in enumerate(retail, 1):
                    print(f"   {rank}. [{s.price_type}] {_price(s)} | {s.domain} | {s.title[:55]}")
                    w.writerow(_row(n, city, item, "retail", rank, s))

    t = max(stats["items"], 1)
    print("\n=== Summary ===")
    print(f"items researched            : {stats['items']}")
    print(f"no suppliers at all         : {stats['no_suppliers']} ({100 * stats['no_suppliers'] // t}%)")
    print(f"at least 1 listed price     : {stats['has_firm']} ({100 * stats['has_firm'] // t}%)")
    print(f"at least 1 any price        : {stats['has_any_price']} ({100 * stats['has_any_price'] // t}%)")
    print(f"at least 1 wholesale price  : {stats['has_bulk_price']} ({100 * stats['has_bulk_price'] // t}%)")
    print(f"\nReview file: {OUT}")


if __name__ == "__main__":
    main()