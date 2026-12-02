import traceback

from procure_ai.db import SessionLocal
from procure_ai.models.db_models import Job
from procure_ai.services.research import run_research

with SessionLocal() as db:
    job = db.query(Job).order_by(Job.created_at.desc()).first()
    if job is None:
        raise SystemExit("No jobs found. Create one with POST /jobs first.")
    print("Latest job:", job.id, "| status:", job.status)
    print("Stored error:", job.error)

print("\nRunning the research directly...")
try:
    report = run_research("10 kg potato", "Jaipur")
    print("OK. Items:", len(report.items))
except Exception:  # noqa: BLE001 - a diagnostic script reports any failure
    traceback.print_exc()