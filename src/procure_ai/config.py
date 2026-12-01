import re

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_SCHEME_RE = re.compile(r"postgres(?:ql)?(?:\+\w+)?://", re.IGNORECASE)


class Settings(BaseSettings):
    groq_api_key: str = ""
    serper_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"  # verify in Groq console
    database_url: str = ""

    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60
    max_jobs_per_day: int = 20

    redis_url: str = "redis://localhost:6379/0"
    job_timeout_seconds: int = 900  # hard limit per research job
    stuck_job_minutes: int = 15  # "running" longer than this is treated as crashed

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, v: str) -> str:
        v = (v or "").strip()
        m = _SCHEME_RE.search(v)
        if not m:
            return v  # the check below reports a clear error
        v = v[m.start():]
        v = v.strip().strip("'\"\u2018\u2019\u201c\u201d")
        v = "postgresql+psycopg://" + v.split("://", 1)[1]
        v = v.replace("&channel_binding=require", "").replace(
            "channel_binding=require&", ""
        )
        return v

    @model_validator(mode="after")
    def check_settings(self):
        if not self.groq_api_key or not self.serper_api_key:
            raise ValueError("GROQ_API_KEY and SERPER_API_KEY must be set in .env")
        if not self.database_url.startswith("postgresql+psycopg://"):
            raise ValueError(
                "DATABASE_URL in .env does not contain a postgresql:// URL. "
                "Run: uv run python -m procure_ai.env_check"
            )
        if len(self.jwt_secret) < 32:
            raise ValueError("JWT_SECRET must be set in .env and be at least 32 characters")
        return self


settings = Settings()