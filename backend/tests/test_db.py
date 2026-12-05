"""Connection rules: Postgres only, encrypted off this machine, pooler-aware. No database needed."""

import pytest
from sqlalchemy.engine import make_url

from app.db import DatabaseConfigError, connect_args_for, make_engine

SESSION_POOLER = "postgresql+psycopg://postgres.abc:pw@aws-0-eu-west-1.pooler.supabase.com:5432/postgres"
TRANSACTION_POOLER = "postgresql+psycopg://postgres.abc:pw@aws-0-eu-west-1.pooler.supabase.com:6543/postgres"


def test_remote_database_gets_encryption_added():
    assert connect_args_for(make_url(SESSION_POOLER)) == {"sslmode": "require"}


def test_explicit_strict_ssl_is_kept():
    assert connect_args_for(make_url(SESSION_POOLER + "?sslmode=verify-full")) == {}


@pytest.mark.parametrize("mode", ["disable", "allow", "prefer"])
def test_unencrypted_remote_connection_is_refused(mode):
    with pytest.raises(DatabaseConfigError, match="unencrypted"):
        connect_args_for(make_url(f"{SESSION_POOLER}?sslmode={mode}"))


def test_transaction_pooler_turns_off_prepared_statements():
    assert connect_args_for(make_url(TRANSACTION_POOLER)) == {"sslmode": "require", "prepare_threshold": None}


@pytest.mark.parametrize(
    "url",
    [
        "postgresql+psycopg://postgres@localhost:5432/mmo_test",
        "postgresql+psycopg://postgres@127.0.0.1/mmo_test",
        "postgresql+psycopg://postgres@/mmo_test?host=/tmp&port=5433",
    ],
)
def test_local_database_needs_no_encryption(url):
    assert "sslmode" not in connect_args_for(make_url(url))


def test_sqlite_is_refused():
    with pytest.raises(DatabaseConfigError, match="PostgreSQL"):
        make_engine("sqlite:///mmo_dev.db")


def test_missing_url_is_explained(monkeypatch):
    from app.config import get_settings

    monkeypatch.delenv("MMO_DATABASE_URL", raising=False)
    get_settings.cache_clear()
    with pytest.raises(DatabaseConfigError, match="MMO_DATABASE_URL is not set"):
        make_engine()
