"""Apply database migrations to your Supabase database.

    python -m scripts.migrate            apply every migration not yet applied
    python -m scripts.migrate --status   list applied and pending migrations, change nothing
    python -m scripts.migrate --local-postgres
                                         on plain Postgres (not Supabase): add a stand-in auth.uid() first

The logic lives in app/migrate.py (the API uses it to check the schema at startup).
"""

from __future__ import annotations

import argparse
import logging
import sys

from app.migrate import (  # noqa: F401 - re-exported for tests and interactive use
    MIGRATIONS_DIR,
    Migration,
    MigrationError,
    applied,
    discover,
    migrate,
    pending,
    plan,
)


def _stub_supabase_auth(engine) -> None:  # noqa: ANN001
    """Supabase provides auth.uid(). Plain Postgres does not, so add one that returns nothing.

    Refuses to touch a database that already has an auth schema (a real Supabase project).
    """
    from sqlalchemy import text

    with engine.begin() as conn:
        if conn.execute(text("SELECT 1 FROM pg_namespace WHERE nspname = 'auth'")).first():
            if not conn.execute(
                text(
                    "SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
                    "WHERE n.nspname = 'auth' AND p.proname = 'mmo_local_stub'"
                )
            ).first():
                raise MigrationError(
                    "This database already has an auth schema (Supabase?). Leave out --local-postgres."
                )
            return
        conn.execute(text("CREATE SCHEMA auth"))
        conn.execute(text("CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS $$ SELECT NULL::uuid $$"))
        # A marker, so a second run knows this schema is the stand-in and not Supabase's.
        conn.execute(text("CREATE FUNCTION auth.mmo_local_stub() RETURNS boolean LANGUAGE sql AS $$ SELECT true $$"))


def main(argv: list[str] | None = None) -> int:
    from app.db import DatabaseConfigError, make_engine

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="Apply database migrations")
    parser.add_argument("--status", action="store_true", help="show applied and pending migrations only")
    parser.add_argument(
        "--local-postgres",
        action="store_true",
        help="plain Postgres for development: create a stand-in auth.uid() that the first migration needs",
    )
    args = parser.parse_args(argv)
    try:
        engine = make_engine()
    except DatabaseConfigError as exc:
        print(f"Migration stopped: {exc}", file=sys.stderr)
        return 1
    try:
        if args.status:
            waiting = set(pending(engine))
            for m in discover():
                print(f"{'pending' if m.filename in waiting else 'applied'}  {m.filename}")
            return 0
        if args.local_postgres:
            _stub_supabase_auth(engine)
        done = migrate(engine)
        print("Applied: " + ", ".join(done) if done else "Nothing to apply: the database is up to date.")
        return 0
    except MigrationError as exc:
        print(f"Migration stopped: {exc}", file=sys.stderr)
        return 1
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
