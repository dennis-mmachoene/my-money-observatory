"""Database migrations for Postgres (Supabase): applied in order, exactly once each.

Run them with the command line wrapper:

    python -m scripts.migrate            apply every migration not yet applied
    python -m scripts.migrate --status   list applied and pending migrations, change nothing

The API also calls pending() at startup and refuses to run on an out-of-date schema.

How it works:
- Migrations are the numbered files in backend/migrations (001_initial.sql, 002_ml.sql, ...).
- A table, schema_migrations, records each applied file with a SHA-256 of its contents.
- Each file runs inside one transaction together with its record, so a failure
  leaves the database exactly as it was.
- If an applied file has been edited since, the runner stops: changing history
  silently is how databases drift apart. Add a new numbered file instead.

The connection comes from MMO_DATABASE_URL.
"""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import Engine, text

log = logging.getLogger("migrate")
MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"  # backend/migrations
NAME_RE = re.compile(r"^\d{3}_[a-z0-9_]+\.sql$")
TRANSACTION_LINE = re.compile(r"^\s*(BEGIN|COMMIT)\s*;\s*$", re.I | re.M)

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    filename VARCHAR(255) PRIMARY KEY,
    checksum VARCHAR(64) NOT NULL,
    applied_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
)
"""


class MigrationError(RuntimeError):
    pass


@dataclass
class Migration:
    filename: str
    sql: str

    @property
    def checksum(self) -> str:
        return hashlib.sha256(self.sql.replace("\r\n", "\n").encode()).hexdigest()

    @property
    def body(self) -> str:
        """The SQL without its own BEGIN/COMMIT: the runner wraps it in a transaction."""
        return TRANSACTION_LINE.sub("", self.sql)


def discover(directory: Path = MIGRATIONS_DIR) -> list[Migration]:
    files = sorted(p for p in directory.glob("*.sql"))
    bad = [p.name for p in files if not NAME_RE.match(p.name)]
    if bad:
        raise MigrationError(f"Migration files must be named like 003_short_name.sql: {', '.join(bad)}")
    numbers = [p.name[:3] for p in files]
    if len(set(numbers)) != len(numbers):
        raise MigrationError("Two migration files share a number.")
    return [Migration(p.name, p.read_text(encoding="utf-8")) for p in files]


def applied(engine: Engine) -> dict[str, str]:
    with engine.begin() as conn:
        conn.execute(text(CREATE_TABLE))
        return dict(conn.execute(text("SELECT filename, checksum FROM schema_migrations")).all())


def plan(engine: Engine, migrations: list[Migration]) -> list[Migration]:
    """The migrations still to apply. Raises if history was edited."""
    done = applied(engine)
    for m in migrations:
        if m.filename in done and done[m.filename] != m.checksum:
            raise MigrationError(
                f"{m.filename} was changed after it was applied. Undo the edit and add a new migration instead."
            )
    unknown = set(done) - {m.filename for m in migrations}
    if unknown:
        raise MigrationError(f"The database has migrations this code does not know: {', '.join(sorted(unknown))}")
    return [m for m in migrations if m.filename not in done]


def pending(engine: Engine, directory: Path = MIGRATIONS_DIR) -> list[str]:
    """Names of migrations not yet applied (raises if history was edited)."""
    return [m.filename for m in plan(engine, discover(directory))]


def migrate(engine: Engine, directory: Path = MIGRATIONS_DIR) -> list[str]:
    if engine.dialect.name != "postgresql":
        raise MigrationError("Migrations run on PostgreSQL only.")
    pending = plan(engine, discover(directory))
    for m in pending:
        log.info("applying %s", m.filename)
        try:
            _apply(engine, m)
        except MigrationError:
            raise
        except Exception as exc:  # noqa: BLE001 - any database error: report it plainly, nothing was kept
            first_line = str(exc).strip().splitlines()[0] if str(exc).strip() else type(exc).__name__
            raise MigrationError(
                f"{m.filename} failed and was rolled back, nothing from it was kept: {first_line}"
            ) from exc
    return [m.filename for m in pending]


def _apply(engine: Engine, m: Migration) -> None:
    with engine.begin() as conn:  # one transaction: the file and its record, or neither
        # Hand the file to Postgres exactly as written: no placeholder parsing, so SQL such as
        # format('%I', ...) inside a DO block reaches the server untouched.
        conn.connection.driver_connection.execute(m.body)
        conn.execute(
            text("INSERT INTO schema_migrations (filename, checksum) VALUES (:f, :c)"),
            {"f": m.filename, "c": m.checksum},
        )
