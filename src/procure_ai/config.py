from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    groq_api_key: str = ""
    serper_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"  # verify in Groq console
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/procure"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @model_validator(mode="after")
    def check_keys(self):
        if not self.groq_api_key or not self.serper_api_key:
            raise ValueError("GROQ_API_KEY and SERPER_API_KEY must be set in .env")
        return self


settings = Settings()