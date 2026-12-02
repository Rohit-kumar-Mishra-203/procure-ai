from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select

from procure_ai.config import settings
from procure_ai.deps import CurrentUser, DbDep
from procure_ai.models.db_models import Job
from procure_ai.models.schemas import LineItem
from procure_ai.services.quota import active_jobs, usage_since_days
from procure_ai.services.units import UNIT_MAP, normalize
from procure_ai.task_queue import enqueue_job

router = APIRouter(prefix="/jobs", tags=["jobs"])

MAX_ITEMS = 15  # one item takes roughly 15-60 s, and a job has a 15 minute limit


class ItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    quantity: float = Field(gt=0, le=1_000_000_000)
    unit: str = Field(min_length=1, max_length=20)
    variety_or_spec: str | None = Field(default=None, max_length=100)
    brand: str | None = Field(default=None, max_length=100)
    category: Literal["packed", "loose", "industrial", "other"] = "other"

    @field_validator("unit")
    @classmethod
    def check_unit(cls, v: str) -> str:
        v = v.strip()
        if v.lower().rstrip(".") not in UNIT_MAP:
            raise ValueError("Unsupported unit")
        return v


class ResearchRequest(BaseModel):
    city: str = Field(min_length=2, max_length=60)
    items: list[ItemIn] = Field(min_length=1, max_length=MAX_ITEMS)


class JobCreated(BaseModel):
    job_id: str
    status: str


class JobSummary(BaseModel):
    job_id: str
    status: str
    city: str
    summary: str
    created_at: datetime


class JobOut(BaseModel):
    job_id: str
    status: str
    error: str | None = None
    result: dict | None = None


def _limit(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail)


def _to_line_item(i: ItemIn) -> LineItem:
    """Build a trusted LineItem. Base units are computed here, never taken from the client."""
    item = LineItem(
        name=i.name.strip().lower(),
        quantity=i.quantity,
        unit=i.unit,
        variety_or_spec=(i.variety_or_spec or "").strip() or None,
        brand=(i.brand or "").strip() or None,
        category=i.category,
    )
    item.base_quantity, item.base_unit = normalize(item.quantity, item.unit)
    return item


@router.post("", response_model=JobCreated, status_code=status.HTTP_202_ACCEPTED)
def create_job(req: ResearchRequest, user: CurrentUser, db: DbDep):
    # 1) too many jobs in flight
    if active_jobs(db, user.id) >= settings.max_active_jobs:
        raise _limit(
            f"You already have {settings.max_active_jobs} jobs running. "
            "Wait for one to finish."
        )

    # 2) daily job count
    since = datetime.now(UTC) - timedelta(days=1)
    used_today = db.scalar(
        select(func.count()).select_from(Job).where(
            Job.user_id == user.id, Job.created_at >= since
        )
    )
    if (used_today or 0) >= settings.max_jobs_per_day:
        raise _limit(f"Daily limit of {settings.max_jobs_per_day} research jobs reached")

    # 3) monthly cost caps
    month = usage_since_days(db, user.id, 30)
    if month.total_tokens >= settings.monthly_token_cap or (
        month.serper_calls >= settings.monthly_serper_cap
    ):
        raise _limit("Monthly usage limit reached. Contact support to raise it.")

    items = [_to_line_item(i) for i in req.items]
    summary = "; ".join(f"{i.quantity:g} {i.unit} {i.name}" for i in items)[:5000]

    job = Job(
        user_id=user.id,
        input_text=summary,
        items=[i.model_dump(mode="json") for i in items],
        city=req.city.strip(),
    )
    db.add(job)
    db.commit()

    try:
        enqueue_job(job.id)
    except Exception:  # noqa: BLE001 - queue down: fail this job cleanly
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
        JobSummary(
            job_id=j.id,
            status=j.status,
            city=j.city,
            summary=j.input_text[:120],
            created_at=j.created_at,
        )
        for j in rows
    ]


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: str, user: CurrentUser, db: DbDep):
    job = db.scalar(select(Job).where(Job.id == job_id, Job.user_id == user.id))
    if job is None:  # same answer for "missing" and "someone else's"
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    return JobOut(job_id=job.id, status=job.status, error=job.error, result=job.result)