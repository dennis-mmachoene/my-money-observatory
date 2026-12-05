from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from app import db as db_module
from app.api.security import limiter
from app.config import get_settings
from app.db import Base

# CI also runs the suite on Postgres by setting MMO_TEST_DATABASE_URL.
PG_URL = os.environ.get("MMO_TEST_DATABASE_URL")
_pg_engine = create_engine(PG_URL, pool_pre_ping=True) if PG_URL else None


@pytest.fixture(autouse=True)
def fresh_db(monkeypatch):
    """Every test gets its own empty database."""
    monkeypatch.setenv("MMO_ENVIRONMENT", "test")
    limiter.reset()  # rate limit counters are per process; start each test clean
    monkeypatch.delenv("MMO_SUPABASE_JWT_SECRET", raising=False)
    get_settings.cache_clear()
    if _pg_engine is not None:
        engine = _pg_engine
        import app.models  # noqa: F401

        Base.metadata.drop_all(engine)
    else:
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    db_module.set_engine(engine)
    db_module.init_db()
    yield engine
    if _pg_engine is None:
        engine.dispose()
    get_settings.cache_clear()
