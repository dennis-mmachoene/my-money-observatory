"""Application settings, read from environment variables (or backend/.env).

Secrets (database password, JWT secret, Anthropic key) live only on the
server. They are never sent to the frontend.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="MMO_", extra="ignore")

    environment: str = Field("development", description="development | test | production")
    # Your Supabase database (session pooler), e.g.
    # postgresql+psycopg://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres
    # Required: there is no SQLite fallback. Encryption (sslmode=require) is added automatically.
    database_url: str | None = None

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
    # Local mode: no sign-in, everything belongs to one fixed dev user. Off unless switched on here,
    # and even then it only answers requests made on this computer (localhost), never through a host.
    local_mode: bool = False
    dev_user_id: str = "00000000-0000-0000-0000-000000000001"

    # Retrain the category model by itself after uploads and corrections (see app/ml/autolearn.py).
    auto_learn: bool = True

    # The analyst (Phase 6). Off until an Anthropic API key is set. The key stays on the server.
    anthropic_api_key: SecretStr | None = None
    anthropic_model: str = "claude-sonnet-5-5"
    # Most tokens one person can use with the analyst per day (UTC). Protects your Anthropic bill.
    ai_daily_token_budget: int = 400_000

    # Rate limits per signed-in user (requests per window). See app/api/security.py.
    rate_limit_uploads_per_hour: int = 30
    rate_limit_training_per_hour: int = 10
    rate_limit_exports_per_hour: int = 10
    rate_limit_requests_per_minute: int = 300
    rate_limit_questions_per_hour: int = 30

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
    def analyst_configured(self) -> bool:
        return self.anthropic_api_key is not None and bool(self.anthropic_api_key.get_secret_value())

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
        if self.local_mode:
            problems.append("MMO_LOCAL_MODE must be off in production.")
        if self.supabase_url and not self.supabase_url.startswith("https://"):
            problems.append("MMO_SUPABASE_URL must use https.")
        if not self.database_url:
            problems.append("Set MMO_DATABASE_URL to your Supabase connection string.")
        if any(o == "*" or "localhost" in o or "127.0.0.1" in o for o in self.cors_origins):
            problems.append("MMO_CORS_ORIGINS must list only your real site address in production.")
        return problems


@lru_cache
def get_settings() -> Settings:
    return Settings()
