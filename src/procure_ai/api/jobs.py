from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from procure_ai.config import settings
from procure_ai.deps import CurrentUser, DbDep
from procure_ai.models.db_models import Job
from procure_ai.task_queue import enqueue_job

router = APIRouter(prefix="/jobs", tags=["jobs"])


class ResearchRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    city: str = Field(min_length=2, max_length=60)


class JobCreated(BaseModel):
    job_id: str
    status: str


class JobSummary(BaseModel):
    job_id: str
    status: str
    city: str
    created_at: datetime


class JobOut(BaseModel):
    job_id: str
    status: str
    error: str | None = None
    result: dict | None = None


@router.post("", response_model=JobCreated, status_code=status.HTTP_202_ACCEPTED)
def create_job(req: ResearchRequest, user: CurrentUser, db: DbDep):
    since = datetime.now(UTC) - timedelta(days=1)
    used = db.scalar(
        select(func.count()).select_from(Job).where(
            Job.user_id == user.id, Job.created_at >= since
        )
    )
    if (used or 0) >= settings.max_jobs_per_day:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Daily limit of {settings.max_jobs_per_day} research jobs reached",
        )

    job = Job(user_id=user.id, input_text=req.text, city=req.city.strip())
    db.add(job)
    db.commit()

    try:
        enqueue_job(job.id)
    except Exception:  # noqa: BLE001 - Redis down: don't leave a job waiting forever
        job.status = "failed"
        job.error = "The job queue is unavailable. Please try again shortly."
        db.commit()
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Job queue unavailable, try again shortly"
        ) from None

    return JobCreated(job_id=job.id, status=job.status)


@router.get("", response_model=list[JobSummary])
def list_jobs(user: CurrentUser, db: DbDep):
    rows = db.scalars(
        select(Job).where(Job.user_id == user.id).order_by(Job.created_at.desc()).limit(50)
    )
    return [
        JobSummary(job_id=j.id, status=j.status, city=j.city, created_at=j.created_at)
        for j in rows
    ]


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: str, user: CurrentUser, db: DbDep):
    job = db.scalar(select(Job).where(Job.id == job_id, Job.user_id == user.id))
    if job is None:  # same answer for "missing" and "someone else's"
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    return JobOut(job_id=job.id, status=job.status, error=job.error, result=job.result)