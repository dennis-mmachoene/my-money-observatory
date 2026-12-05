"""Application settings, read from environment variables (or backend/.env).

Secrets (database password, JWT secret, Anthropic key) live only on the
server. They are never sent to the frontend.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="MMO_", extra="ignore")

    environment: str = Field("development", description="development | test | production")
    # Supabase Postgres in production, e.g.
    # postgresql+psycopg://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres
    database_url: str = "sqlite:///./mmo_dev.db"

    # Supabase project JWT secret (Settings > API). Required in production.
    supabase_jwt_secret: str | None = None
    supabase_jwt_audience: str = "authenticated"

    max_upload_mb: int = 15
    cors_origins: list[str] = ["http://localhost:5173"]
    dev_user_id: str = "00000000-0000-0000-0000-000000000001"

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
