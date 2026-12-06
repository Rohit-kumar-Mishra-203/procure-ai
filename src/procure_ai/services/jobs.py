import time
from datetime import UTC, datetime, timedelta

from langsmith.run_helpers import get_current_run_tree
from sqlalchemy import select

from procure_ai.config import settings
from procure_ai.db import SessionLocal
from procure_ai.models.db_models import Job
from procure_ai.models.schemas import LineItem
from procure_ai.observability import flush, traced, user_tag
from procure_ai.services.research import run_research, run_research_items
from procure_ai.usage import Usage, start_tracking

ATTEMPTS = 2  # one automatic retry for temporary failures (rate limits, network)


def _save_usage(job: Job, u: Usage) -> None:
    job.groq_calls = u.groq_calls
    job.prompt_tokens = u.prompt_tokens
    job.completion_tokens = u.completion_tokens
    job.serper_calls = u.serper_calls
    job.pages_fetched = u.pages_fetched


@traced(
    name="research_job",
    run_type="chain",
    process_inputs=lambda i: {"job_id": i.get("job_id")},
)
def run_job(job_id: str) -> None:
    """Entry point for the worker. Traces the job and always sends the traces."""
    try:
        _run_job(job_id)
    finally:
        flush()  # the worker process may exit right after this job


def _run_job(job_id: str) -> None:
    """Runs one research job and stores the result and its cost. Never raises."""
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        # only start jobs that are still waiting: protects against double runs
        if job is None or job.status != "queued":
            return
        job.status = "running"
        db.commit()

        rt = get_current_run_tree()
        if rt is not None:
            rt.metadata["user"] = user_tag(job.user_id)
            rt.metadata["city"] = job.city

        usage = start_tracking()  # counts retries too, because they cost real money
        last_error = ""
        for attempt in range(1, ATTEMPTS + 1):
            try:
                if job.items:  # confirmed items from the review screen
                    items = [LineItem.model_validate(i) for i in job.items]
                    report = run_research_items(items, job.city)
                else:  # older jobs that only stored text
                    report = run_research(job.input_text, job.city)
                job.result = report.model_dump(mode="json")
                job.status = "done"
                job.error = None
                _save_usage(job, usage)
                db.commit()
                return
            except Exception as e:  # noqa: BLE001 - a job must never crash the worker
                last_error = f"{type(e).__name__}: {e}"[:1000]
                if attempt < ATTEMPTS:
                    time.sleep(5)

        job.status = "failed"
        job.error = last_error
        _save_usage(job, usage)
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