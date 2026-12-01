import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from procure_ai.config import settings
from procure_ai.db import SessionLocal
from procure_ai.models.db_models import Job
from procure_ai.services.research import run_research

ATTEMPTS = 2  # one automatic retry for temporary failures (rate limits, network)


def run_job(job_id: str) -> None:
    """Runs one research job and stores the result. Never raises."""
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        # only start jobs that are still waiting: protects against double runs
        if job is None or job.status != "queued":
            return
        job.status = "running"
        db.commit()

        last_error = ""
        for attempt in range(1, ATTEMPTS + 1):
            try:
                report = run_research(job.input_text, job.city)
                job.result = report.model_dump(mode="json")
                job.status = "done"
                job.error = None
                db.commit()
                return
            except Exception as e:  # noqa: BLE001 - a job must never crash the worker
                last_error = f"{type(e).__name__}: {e}"[:1000]
                if attempt < ATTEMPTS:
                    time.sleep(5)

        job.status = "failed"
        job.error = last_error
        db.commit()


def recover_stuck_jobs() -> int:
    """Mark jobs stuck in 'running' (worker crashed or was killed) as failed."""
    cutoff = datetime.now(UTC) - timedelta(minutes=settings.stuck_job_minutes)
    with SessionLocal() as db:
        stuck = db.scalars(
            select(Job).where(Job.status == "running", Job.updated_at < cutoff)
        ).all()
        for job in stuck:
            job.status = "failed"
            job.error = "The worker stopped before finishing. Please submit the job again."
        db.commit()
        return len(stuck)