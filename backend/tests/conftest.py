"""Test setup.

Database tests run only on a throwaway PostgreSQL named in MMO_TEST_DATABASE_URL (CI provides
one). Without it they are skipped; tests that need no database always run. The fixture drops
and recreates every table, so it refuses any URL that could be real data: a Supabase host, or a
database whose name does not contain "test".
"""

from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from app import db as db_module
from app.api.security import limiter
from app.config import Settings, get_settings
from app.db import Base

# Never read backend/.env in tests: it holds your real Supabase URL and secrets.
Settings.model_config["env_file"] = None

PG_URL = os.environ.get("MMO_TEST_DATABASE_URL")


def _safe_test_url(raw: str) -> str:
    url = make_url(raw)
    host = (url.host or "").lower()
    if "supabase" in host:
        raise pytest.UsageError(
            "MMO_TEST_DATABASE_URL points at Supabase. Tests drop tables: use a throwaway Postgres."
        )
    if "test" not in (url.database or "").lower():
        raise pytest.UsageError("MMO_TEST_DATABASE_URL must name a database containing 'test' (tests drop tables).")
    return raw


_pg_engine = create_engine(_safe_test_url(PG_URL), pool_pre_ping=True) if PG_URL else None


@pytest.fixture(autouse=True)
def test_settings(monkeypatch):
    """Every test: test mode, no sign-in configured, no background learning, fresh rate limits."""
    monkeypatch.setenv("MMO_ENVIRONMENT", "test")
    # Background learning would relabel rows behind other tests' backs; its own tests switch it on.
    monkeypatch.setenv("MMO_AUTO_LEARN", "false")
    # Tests run as the dev user, through the test client (which counts as this computer).
    monkeypatch.setenv("MMO_LOCAL_MODE", "true")
    for name in ("MMO_SUPABASE_JWT_SECRET", "MMO_SUPABASE_URL", "MMO_DATABASE_URL"):
        monkeypatch.delenv(name, raising=False)
    limiter.reset()
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def db():
    """An empty schema on the throwaway Postgres, rebuilt for each test."""
    if _pg_engine is None:
        pytest.skip("needs a throwaway Postgres: set MMO_TEST_DATABASE_URL")
    import app.models  # noqa: F401 - registers every table

    Base.metadata.drop_all(_pg_engine)
    Base.metadata.create_all(_pg_engine)
    db_module.set_engine(_pg_engine)
    yield _pg_engine
