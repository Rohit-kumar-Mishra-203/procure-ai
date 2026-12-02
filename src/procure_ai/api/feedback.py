from typing import Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from procure_ai import rate_limit
from procure_ai.deps import CurrentUser, DbDep
from procure_ai.models.db_models import Feedback, Job

router = APIRouter(prefix="/feedback", tags=["feedback"])


class FeedbackIn(BaseModel):
    job_id: str = Field(min_length=36, max_length=36)
    item_name: str = Field(min_length=1, max_length=100)
    supplier_link: str = Field(min_length=1, max_length=2000)
    kind: Literal["wrong_price", "wrong_product", "wrong_city", "good", "other"]
    note: str | None = Field(default=None, max_length=500)


@router.post("", status_code=status.HTTP_201_CREATED)
def send_feedback(req: FeedbackIn, user: CurrentUser, db: DbDep):
    if not rate_limit.allow(f"feedback:{user.id}", 100, 3600):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many reports. Try later.")
    # the job must belong to this user
    job = db.scalar(select(Job.id).where(Job.id == req.job_id, Job.user_id == user.id))
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    db.add(
        Feedback(
            user_id=user.id,
            job_id=req.job_id,
            item_name=req.item_name.strip(),
            supplier_link=req.supplier_link,
            kind=req.kind,
            note=(req.note or "").strip() or None,
        )
    )
    db.commit()
    return {"ok": True}