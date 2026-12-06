import pytest
from sqlalchemy import func, select

from app.db import session_scope
from app.etl.service import import_statement
from app.ml import classifier
from app.models import AuditLog, ModelRun, Transaction
from tests.ml_helpers import long_history_csv

pytestmark = pytest.mark.usefixtures("db")

USER = "user-ml"


def _load(n=18):
    import_statement(USER, "h.csv", long_history_csv(n))


def _spaza(s):
    return s.scalars(
        select(Transaction).where(Transaction.user_id == USER, Transaction.description.like("%Zandi Spaza%"))
    ).all()


def _correct(n):
    """The user tells us the first n spaza payments are groceries."""
    with session_scope() as s:
        for t in sorted(_spaza(s), key=lambda t: t.posting_date)[:n]:
            t.category, t.category_source, t.category_confidence = "groceries", "user", 1.0


def test_refuses_with_too_little_data():
    _load(n=6)  # 6 months x 13 trusted rows = 78, below the minimum
    with session_scope() as s:
        r = classifier.train_and_apply(s, USER)
        assert not r["available"] and r["status"] == "insufficient_data"
        assert "200" in r["explanation"]
    with session_scope() as s:
        run = s.scalar(select(ModelRun))
        assert run.status == "insufficient_data"
        assert s.scalar(select(func.count()).where(Transaction.category_source == "model")) == 0


def test_learns_from_user_corrections():
    _load()
    _correct(8)
    with session_scope() as s:
        r = classifier.train_and_apply(s, USER)
        assert r["accepted"], r["explanation"]
        assert r["metrics"]["accuracy"] > r["metrics"]["baseline_accuracy"]
        assert r["metrics"]["your_corrections_used"] == 8
        assert r["changed"] > 0
    with session_scope() as s:
        rows = _spaza(s)
        user_rows = [t for t in rows if t.category_source == "user"]
        model_rows = [t for t in rows if t.category_source == "model"]
        assert len(user_rows) == 8 and all(t.category == "groceries" for t in user_rows)
        assert model_rows and all(t.category == "groceries" for t in model_rows)
        assert all(t.category_confidence >= classifier.APPLY_PROBABILITY for t in model_rows)
        assert all(t.needs_review and classifier.MODEL_REASON in t.review_reasons for t in model_rows)
        assert s.scalar(select(AuditLog).where(AuditLog.action == "ml_recategorise")).after["changed"] == r["changed"]


def test_never_changes_user_categories_or_hard_facts():
    _load()
    _correct(8)
    with session_scope() as s:
        fee = s.scalar(select(Transaction).where(Transaction.category == "bank_fees").limit(1))
        fee.category_confidence = 0.1  # even if a fee looked uncertain, it is decided by fact
        # The user insists one spaza payment is a gift; the model must not undo that.
        odd = sorted(_spaza(s), key=lambda t: t.posting_date)[-1]
        odd.category, odd.category_source, odd.category_confidence = "gifts_donations", "user", 1.0
        odd_id, fee_id = odd.id, fee.id
    with session_scope() as s:
        classifier.train_and_apply(s, USER)
    with session_scope() as s:
        assert s.get(Transaction, odd_id).category == "gifts_donations"
        assert s.get(Transaction, fee_id).category == "bank_fees"
        assert s.get(Transaction, fee_id).category_source == "rule"


def test_dry_run_changes_nothing():
    _load()
    _correct(8)
    with session_scope() as s:
        r = classifier.train_and_apply(s, USER, dry_run=True)
        assert r["dry_run"] and r["changed"] > 0 and r["changes"][0]["to"] == "groceries"
    with session_scope() as s:
        assert s.scalar(select(func.count()).where(Transaction.category_source == "model")) == 0
        assert s.scalar(select(ModelRun)).applied == 0


def test_without_corrections_it_says_the_score_mostly_copies_rules():
    _load()
    with session_scope() as s:
        r = classifier.train_and_apply(s, USER, dry_run=True)
        assert "copies" in r["explanation"]
        assert "on_your_corrections" not in r["metrics"]


def test_model_rows_are_not_used_for_training():
    _load()
    _correct(8)
    with session_scope() as s:
        classifier.train_and_apply(s, USER)
    with session_scope() as s:
        ts = classifier.training_set(s, USER)
        assert all(t.category_source != "model" for t in ts.rows)
