"""Database engine and session handling (SQLAlchemy 2.0). Postgres only (Supabase).

Connection rules:
- Only PostgreSQL is accepted. There is no SQLite fallback: the app runs against
  your Supabase database, and tests run against a throwaway Postgres.
- Any database that is not on this machine must use an encrypted connection.
  If the URL does not say how, sslmode=require is added; a URL asking for no
  encryption is refused.
- Supabase's transaction pooler (port 6543) cannot use prepared statements, so
  they are switched off for it. The session pooler (port 5432) keeps them.
- Tables are never created here. The schema comes from the numbered migrations
  (python -m scripts.migrate), which also set up row level security.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.engine import URL, Engine, make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
TRANSACTION_POOLER_PORT = 6543
UNSAFE_SSL_MODES = {"disable", "allow", "prefer"}


class Base(DeclarativeBase):
    pass


class DatabaseConfigError(RuntimeError):
    """The database URL is missing or unsafe. The message says how to fix it."""


def _is_local(url: URL) -> bool:
    host = url.host or url.query.get("host") or ""
    if isinstance(host, tuple):
        host = host[0]
    return not host or host in LOCAL_HOSTS or str(host).startswith("/")


def connect_args_for(url: URL) -> dict:
    """Extra driver settings for this URL: encryption and pooler handling."""
    if url.get_backend_name() != "postgresql":
        raise DatabaseConfigError(
            "MMO_DATABASE_URL must be a PostgreSQL URL (your Supabase connection string), "
            "starting with postgresql+psycopg://"
        )
    args: dict = {}
    mode = url.query.get("sslmode")
    if not _is_local(url):
        if mode in UNSAFE_SSL_MODES:
            raise DatabaseConfigError(f"sslmode={mode} would allow an unencrypted connection. Use sslmode=require.")
        if not mode:
            args["sslmode"] = "require"
    if url.port == TRANSACTION_POOLER_PORT:
        args["prepare_threshold"] = None  # the transaction pooler cannot keep prepared statements
    return args


def make_engine(url: str | None = None) -> Engine:
    raw = url or get_settings().database_url
    if not raw:
        raise DatabaseConfigError(
            "MMO_DATABASE_URL is not set. Put your Supabase session pooler connection string in backend/.env "
            "(see docs/DATABASE.md)."
        )
    parsed = make_url(raw)
    return create_engine(parsed, pool_pre_ping=True, connect_args=connect_args_for(parsed))


_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    global _engine, _SessionLocal
    if _engine is None:
        _engine = make_engine()
        _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def set_engine(engine: Engine) -> None:
    """Used by tests and scripts to point the app at another database."""
    global _engine, _SessionLocal
    _engine = engine
    _SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


@contextmanager
def session_scope() -> Iterator[Session]:
    get_engine()
    assert _SessionLocal is not None
    session = _SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_session() -> Iterator[Session]:
    """FastAPI dependency."""
    with session_scope() as s:
        yield s
