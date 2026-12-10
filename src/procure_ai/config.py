import re

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_SCHEME_RE = re.compile(r"postgres(?:ql)?(?:\+\w+)?://", re.IGNORECASE)


class Settings(BaseSettings):
    groq_api_key: str = ""
    serper_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"  # verify in Groq console
    database_url: str = ""

    # IndiaMART data through an Apify actor (leave empty to use Google only)
    apify_token: str = ""
    apify_actor_id: str = ""
    apify_input_template: str = ""
    apify_max_results: int = 20

    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15  # short: renewed silently by the refresh cookie
    refresh_token_days: int = 30  # sliding: every use extends it

    redis_url: str = "redis://localhost:6379/0"
    job_timeout_seconds: int = 900
    stuck_job_minutes: int = 15

    # usage controls
    max_jobs_per_day: int = 20
    max_active_jobs: int = 3
    monthly_token_cap: int = 3_000_000
    monthly_serper_cap: int = 1_500

    # caching (0 turns a cache off)
    search_cache_hours: int = 12
    page_cache_hours: int = 24

    environment: str = "development"
    cors_origins: str = "http://localhost:3000"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def apify_enabled(self) -> bool:
        return bool(self.apify_token and self.apify_actor_id and self.apify_input_template)

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, v: str) -> str:
        v = (v or "").strip()
        m = _SCHEME_RE.search(v)
        if not m:
            return v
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