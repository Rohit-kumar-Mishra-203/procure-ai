from fastapi import APIRouter
from pydantic import BaseModel

from procure_ai.config import settings
from procure_ai.deps import CurrentUser, DbDep
from procure_ai.services.quota import usage_since_days

router = APIRouter(tags=["usage"])


class UsageOut(BaseModel):
    period_days: int
    jobs: int
    groq_calls: int
    total_tokens: int
    serper_calls: int
    pages_fetched: int
    token_cap: int
    serper_cap: int


@router.get("/usage", response_model=UsageOut)
def my_usage(user: CurrentUser, db: DbDep):
    u = usage_since_days(db, user.id, 30)
    return UsageOut(
        period_days=30,
        jobs=u.jobs,
        groq_calls=u.groq_calls,
        total_tokens=u.total_tokens,
        serper_calls=u.serper_calls,
        pages_fetched=u.pages_fetched,
        token_cap=settings.monthly_token_cap,
        serper_cap=settings.monthly_serper_cap,
    )