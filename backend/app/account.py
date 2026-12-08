"""Data export and full deletion for one user.

Export gives back everything stored about the user, in JSON (one file) or CSV
(a zip with one file per table). Deletion removes every row the user owns, in
an order that respects foreign keys, inside one transaction: it either all
happens or none of it does.

The sign-in account itself lives in Supabase Auth, not in this database. It is
deleted there (see docs/SECURITY.md).
"""

from __future__ import annotations

import csv
import io
import json
import logging
import zipfile
from datetime import UTC, date, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import (
    Account,
    AiUsage,
    AnomalyFeedback,
    AuditLog,
    Conversation,
    ConversationMessage,
    Goal,
    ImportRecord,
    ModelRun,
    PossibleDuplicate,
    Transaction,
    TransactionSource,
    UserRule,
)

log = logging.getLogger(__name__)

# Order matters for deletion: children before parents.
OWNED_TABLES = [
    PossibleDuplicate,
    Transaction,
    ImportRecord,
    Account,
    UserRule,
    ModelRun,
    AnomalyFeedback,
    Goal,
    AiUsage,
    ConversationMessage,
    Conversation,
    AuditLog,
]
DELETE_CONFIRMATION = "delete all my data"


def _row(obj) -> dict:
    out = {}
    for col in obj.__table__.columns:
        value = getattr(obj, col.key)
        if isinstance(value, datetime | date):
            value = value.isoformat()
        out[col.key] = value
    return out


def _sources(session: Session, user_id: str) -> list[TransactionSource]:
    return session.scalars(
        select(TransactionSource).join(Transaction).where(Transaction.user_id == user_id).order_by(TransactionSource.id)
    ).all()


def collect(session: Session, user_id: str) -> dict[str, list[dict]]:
    """Every row the user owns, table by table."""
    data: dict[str, list[dict]] = {}
    for model in OWNED_TABLES:
        rows = session.scalars(select(model).where(model.user_id == user_id)).all()
        data[model.__tablename__] = [_row(r) for r in rows]
    data[TransactionSource.__tablename__] = [_row(r) for r in _sources(session, user_id)]
    return data


def export_json(session: Session, user_id: str) -> bytes:
    payload = {
        "exported_at": datetime.now(UTC).isoformat(),
        "user_id": user_id,
        "format": "My Money Observatory export v1. Money values are in cents.",
        "tables": collect(session, user_id),
    }
    return json.dumps(payload, indent=2, ensure_ascii=False, default=str).encode()


def _cell(value):
    """One CSV cell. Text starting with = + - @ (or a tab or return) gets a leading apostrophe, so a
    crafted payment reference cannot run as a formula when the file is opened in a spreadsheet."""
    if isinstance(value, list | dict):
        value = json.dumps(value)
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def export_csv_zip(session: Session, user_id: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for table, rows in collect(session, user_id).items():
            text = io.StringIO()
            if rows:
                writer = csv.DictWriter(text, fieldnames=list(rows[0].keys()))
                writer.writeheader()
                for r in rows:
                    writer.writerow({k: _cell(v) for k, v in r.items()})
            zf.writestr(f"{table}.csv", text.getvalue())
        zf.writestr("README.txt", "My Money Observatory export. One CSV per table. Money values are in cents.\n")
    return buffer.getvalue()


def counts(session: Session, user_id: str) -> dict[str, int]:
    out = {m.__tablename__: session.scalar(select(func.count()).where(m.user_id == user_id)) for m in OWNED_TABLES}
    out[TransactionSource.__tablename__] = session.scalar(
        select(func.count()).select_from(TransactionSource).join(Transaction).where(Transaction.user_id == user_id)
    )
    return out


def delete_everything(session: Session, user_id: str) -> dict[str, int]:
    """Remove every row the user owns. The caller's session commits (or rolls back) as one unit."""
    removed = {}
    tx_ids = select(Transaction.id).where(Transaction.user_id == user_id)
    result = session.execute(delete(TransactionSource).where(TransactionSource.transaction_id.in_(tx_ids)))
    removed[TransactionSource.__tablename__] = result.rowcount
    for model in OWNED_TABLES:
        result = session.execute(delete(model).where(model.user_id == user_id))
        removed[model.__tablename__] = result.rowcount
    log.info("deleted all data for user=%s rows=%d", user_id, sum(removed.values()))
    return removed
