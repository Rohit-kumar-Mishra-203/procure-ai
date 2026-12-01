from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from procure_ai.models.db_models import Job


@dataclass
class PeriodUsage:
    jobs: int
    groq_calls: int
    prompt_tokens: int
    completion_tokens: int
    serper_calls: int
    pages_fetched: int

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


def usage_since_days(db: Session, user_id: str, days: int = 30) -> PeriodUsage:
    since = datetime.now(UTC) - timedelta(days=days)
    row = db.execute(
        select(
            func.count(Job.id),
            func.coalesce(func.sum(Job.groq_calls), 0),
            func.coalesce(func.sum(Job.prompt_tokens), 0),
            func.coalesce(func.sum(Job.completion_tokens), 0),
            func.coalesce(func.sum(Job.serper_calls), 0),
            func.coalesce(func.sum(Job.pages_fetched), 0),
        ).where(Job.user_id == user_id, Job.created_at >= since)
    ).one()
    return PeriodUsage(*(int(x) for x in row))


def active_jobs(db: Session, user_id: str) -> int:
    return int(
        db.scalar(
            select(func.count(Job.id)).where(
                Job.user_id == user_id, Job.status.in_(("queued", "running"))
            )
        )
        or 0
    )