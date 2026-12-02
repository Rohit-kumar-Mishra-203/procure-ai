import sys
from pathlib import Path

from procure_ai.services.research import run_research

text = sys.argv[1] if len(sys.argv) > 1 else "10 kg potato"
city = sys.argv[2] if len(sys.argv) > 2 else "Jaipur"

report = run_research(text, city)

for ir in report.items:
    it = ir.item
    print(f"\n=== {it.name} ({it.quantity} {it.unit}) in {ir.city} ===")
    print(
        f"typical: {ir.typical_price}/{it.base_unit} | by type: {ir.typical_by_type} "
        f"| mandi: {ir.benchmark_range}"
    )
    for s in ir.suppliers:
        price = (
            f"{s.price_per_base}/{s.base_unit} ~ {s.est_total}"
            if s.price_per_base
            else "no price"
        )
        print(f"\n[{s.score:5.1f}] {s.domain} | {s.price_type} | {s.confidence} | {price}")
        print(f"        {s.link[:90]}")
        for r in s.reasons:
            print(f"        + {r}")
        for w in s.warnings:
            print(f"        ! {w}")

# the full structured JSON, which is what the API returns
Path("report.json").write_text(report.model_dump_json(indent=2), encoding="utf-8")
print("\nSaved report.json")