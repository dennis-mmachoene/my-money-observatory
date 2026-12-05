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
    # postgresql+psycopg://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
    database_url: str = "sqlite:///./mmo_dev.db"

    # Supabase project URL, e.g. https://<project-ref>.supabase.co. When set, access tokens are verified
    # with the project's public signing keys (JWKS), the recommended method.
    supabase_url: str | None = None
    # Legacy shared JWT secret. Only used when the project still signs tokens with HS256.
    supabase_jwt_secret: str | None = None
    supabase_jwt_audience: str = "authenticated"
    jwks_cache_seconds: int = 600

    max_upload_mb: int = 15
    max_pdf_pages: int = 300
    cors_origins: list[str] = ["http://localhost:5173"]
    dev_user_id: str = "00000000-0000-0000-0000-000000000001"

    # Rate limits per signed-in user (requests per window). See app/api/security.py.
    rate_limit_uploads_per_hour: int = 30
    rate_limit_training_per_hour: int = 10
    rate_limit_exports_per_hour: int = 10
    rate_limit_requests_per_minute: int = 300

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def jwt_issuer(self) -> str | None:
        return f"{self.supabase_url.rstrip('/')}/auth/v1" if self.supabase_url else None

    @property
    def jwks_url(self) -> str | None:
        return f"{self.jwt_issuer}/.well-known/jwks.json" if self.jwt_issuer else None

    @property
    def auth_configured(self) -> bool:
        return bool(self.supabase_url or self.supabase_jwt_secret)

    def production_problems(self) -> list[str]:
        """Settings that are unsafe in production. The API refuses to start if any are found."""
        if not self.is_production:
            return []
        problems = []
        if not self.auth_configured:
            problems.append("Set MMO_SUPABASE_URL (or the legacy MMO_SUPABASE_JWT_SECRET) so tokens can be verified.")
        if self.supabase_url and not self.supabase_url.startswith("https://"):
            problems.append("MMO_SUPABASE_URL must use https.")
        if not self.database_url.startswith("postgresql"):
            problems.append("MMO_DATABASE_URL must point to Postgres in production, not SQLite.")
        elif "sslmode=require" not in self.database_url and "sslmode=verify" not in self.database_url:
            problems.append("MMO_DATABASE_URL must include sslmode=require so the database connection is encrypted.")
        if any(o == "*" or "localhost" in o or "127.0.0.1" in o for o in self.cors_origins):
            problems.append("MMO_CORS_ORIGINS must list only your real site address in production.")
        return problems


@lru_cache
def get_settings() -> Settings:
    return Settings()
