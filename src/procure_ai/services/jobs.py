from procure_ai.db import SessionLocal
from procure_ai.models.db_models import Job
from procure_ai.services.research import run_research


def run_job(job_id: str) -> None:
    """Runs one research job and stores the result. Never raises."""
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        if job is None:
            return
        job.status = "running"
        db.commit()
        try:
            report = run_research(job.input_text, job.city)
            job.result = report.model_dump(mode="json")
            job.status = "done"
        except Exception as e:  # noqa: BLE001 - a job must never crash the worker
            job.status = "failed"
            job.error = str(e)[:1000]
        db.commit()