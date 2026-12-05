"""Optional check against your own statements. Never runs in CI.

MMO_REAL_DATA_DIR=C:/path/to/statements MMO_TEST_DATABASE_URL=<throwaway postgres> pytest -m realdata
"""

import os
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.db import session_scope
from app.etl.service import import_statement
from app.models import Transaction

DATA = os.environ.get("MMO_REAL_DATA_DIR")
pytestmark = [
    pytest.mark.realdata,
    pytest.mark.skipif(not DATA, reason="MMO_REAL_DATA_DIR not set"),
    pytest.mark.usefixtures("db"),
]


def test_full_history_reconciles_and_is_idempotent():
    files = sorted(p for p in Path(DATA).iterdir() if p.suffix.lower() in {".csv", ".pdf"})
    for f in files:
        import_statement("me", f.name, f.read_bytes())
    with session_scope() as s:
        n1 = s.scalar(select(func.count()).select_from(Transaction))
        first = s.scalars(select(Transaction).order_by(Transaction.posting_date, Transaction.id)).first()
        net = s.scalar(select(func.sum(Transaction.amount_cents)))
    for f in files:
        assert import_statement("me", f.name, f.read_bytes()).rows_inserted == 0
    with session_scope() as s:
        assert s.scalar(select(func.count()).select_from(Transaction)) == n1
    assert n1 > 0 and first is not None and net is not None
