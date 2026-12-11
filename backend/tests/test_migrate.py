"""The migration runner, against real Postgres (runs in CI's Postgres job; skipped on SQLite).

Each test works in its own throwaway schema, so it never touches the tables
the other tests use.
"""

import os
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, text

import app.models  # noqa: F401 - registers every table
from app.db import Base
from scripts import migrate

PG_URL = os.environ.get("MMO_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not PG_URL, reason="needs Postgres (MMO_TEST_DATABASE_URL)")


@pytest.fixture
def schema_engine():
    schema = f"mig_{uuid.uuid4().hex[:8]}"
    admin = create_engine(PG_URL)
    with admin.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema}"))
        # Supabase provides auth.uid(); plain Postgres in CI needs a stand-in for the RLS policies.
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS auth"))
        conn.execute(
            text("CREATE OR REPLACE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS $$ SELECT NULL::uuid $$")
        )
    engine = create_engine(PG_URL, connect_args={"options": f"-csearch_path={schema}"})
    yield engine, schema
    engine.dispose()
    with admin.begin() as conn:
        conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
    admin.dispose()


def test_migrations_build_the_schema_the_models_expect(schema_engine):
    engine, schema = schema_engine
    applied = migrate.migrate(engine)
    assert applied == [m.filename for m in migrate.discover()]
    insp = inspect(engine)
    for table in Base.metadata.sorted_tables:
        db_cols = {c["name"] for c in insp.get_columns(table.name, schema=schema)}
        assert db_cols == {c.name for c in table.columns}, table.name
    with engine.connect() as conn:
        rls = dict(
            conn.execute(
                text("SELECT tablename, rowsecurity FROM pg_tables WHERE schemaname = :s"), {"s": schema}
            ).all()
        )
    assert all(rls[t.name] for t in Base.metadata.sorted_tables), rls


def test_supabase_public_roles_get_no_access(schema_engine):
    """Simulate Supabase's anon and authenticated roles: after the migrations they can read nothing."""
    engine, schema = schema_engine
    admin = create_engine(PG_URL)
    with admin.begin() as conn:
        for role in ("anon", "authenticated"):
            conn.execute(
                text(f"DO $$ BEGIN CREATE ROLE {role} NOLOGIN; EXCEPTION WHEN duplicate_object THEN NULL; END $$")
            )
            conn.execute(text(f"GRANT USAGE ON SCHEMA {schema} TO {role}"))
            # Supabase grants these by default; the lockdown must take them away again.
            conn.execute(text(f"ALTER DEFAULT PRIVILEGES IN SCHEMA {schema} GRANT ALL ON TABLES TO {role}"))
    admin.dispose()
    migrate.migrate(engine)
    with engine.connect() as conn:
        tables = [
            r[0] for r in conn.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = :s"), {"s": schema})
        ]
        assert "user_rules" in tables
        for t in tables:
            for role in ("anon", "authenticated"):
                for priv in ("SELECT", "INSERT", "UPDATE", "DELETE"):
                    assert not conn.execute(
                        text("SELECT has_table_privilege(:r, :t, :p)"), {"r": role, "t": f"{schema}.{t}", "p": priv}
                    ).scalar(), (role, t, priv)
        policies = conn.execute(text("SELECT count(*) FROM pg_policies WHERE schemaname = :s"), {"s": schema}).scalar()
        assert policies == 0  # row level security on, no policies: nobody but the owner sees rows


def test_running_twice_changes_nothing(schema_engine):
    engine, _ = schema_engine
    migrate.migrate(engine)
    assert migrate.migrate(engine) == []


def test_edited_history_is_refused(schema_engine, tmp_path: Path):
    engine, _ = schema_engine
    (tmp_path / "001_first.sql").write_text("BEGIN;\nCREATE TABLE t1 (id int);\nCOMMIT;\n")
    assert migrate.migrate(engine, tmp_path) == ["001_first.sql"]
    (tmp_path / "001_first.sql").write_text("CREATE TABLE t1 (id int, sneaky int);\n")
    with pytest.raises(migrate.MigrationError, match="changed after it was applied"):
        migrate.migrate(engine, tmp_path)


def test_line_endings_do_not_count_as_edits(schema_engine, tmp_path: Path):
    engine, _ = schema_engine
    (tmp_path / "001_first.sql").write_bytes(b"CREATE TABLE t1 (id int);\n")
    migrate.migrate(engine, tmp_path)
    (tmp_path / "001_first.sql").write_bytes(b"CREATE TABLE t1 (id int);\r\n")  # Windows checkout
    assert migrate.migrate(engine, tmp_path) == []


def test_a_failing_migration_leaves_no_trace(schema_engine, tmp_path: Path):
    engine, schema = schema_engine
    (tmp_path / "001_ok.sql").write_text("CREATE TABLE ok_table (id int);")
    (tmp_path / "002_broken.sql").write_text("CREATE TABLE half_done (id int);\nTHIS IS NOT SQL;")
    with pytest.raises(migrate.MigrationError, match="002_broken.sql failed and was rolled back"):
        migrate.migrate(engine, tmp_path)
    tables = set(inspect(engine).get_table_names(schema=schema))
    assert "ok_table" in tables and "half_done" not in tables
    assert migrate.applied(engine).keys() == {"001_ok.sql"}


def test_bad_file_names_are_refused(tmp_path: Path):
    (tmp_path / "1_bad.sql").write_text("SELECT 1;")
    with pytest.raises(migrate.MigrationError, match="named like"):
        migrate.discover(tmp_path)


def test_sqlite_is_refused():
    with pytest.raises(migrate.MigrationError, match="PostgreSQL"):
        migrate.migrate(create_engine("sqlite://"))


def test_local_postgres_option_refuses_a_database_that_already_has_auth(schema_engine):
    """Audit F20: the plain-Postgres stand-in must never be created inside a real Supabase project."""
    engine, _ = schema_engine  # its auth schema has no stand-in marker, like a real Supabase project
    with pytest.raises(migrate.MigrationError, match="already has an auth schema"):
        migrate._stub_supabase_auth(engine)
