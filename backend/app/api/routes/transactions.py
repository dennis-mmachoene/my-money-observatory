"""The transaction explorer: search, filter, inspect, correct. Every change is audited."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.analytics.categories import CATEGORIES, categorise
from app.api.auth import CurrentUser, get_current_user
from app.db import get_session
from app.models import AuditLog, ImportRecord, Transaction, TransactionSource

router = APIRouter(prefix="/transactions", tags=["transactions"])


class TransactionOut(BaseModel):
    id: str
    posting_date: date
    transaction_at: str | None
    description: str
    merchant: str | None
    amount_cents: int
    balance_cents: int | None
    direction: str
    tx_type: str
    bank_category: str | None
    category: str | None
    category_source: str | None
    category_confidence: float | None
    user_note: str | None
    user_flag: str | None
    is_fee: bool
    is_internal_transfer: bool
    needs_review: bool
    review_reasons: list[str]

    @classmethod
    def of(cls, t: Transaction) -> TransactionOut:
        return cls(
            id=t.id,
            posting_date=t.posting_date,
            transaction_at=t.transaction_at.isoformat() if t.transaction_at else None,
            description=t.description,
            merchant=t.merchant,
            amount_cents=t.amount_cents,
            balance_cents=t.balance_cents,
            direction=t.direction,
            tx_type=t.tx_type,
            bank_category=t.bank_category,
            category=t.category,
            category_source=t.category_source,
            category_confidence=t.category_confidence,
            user_note=t.user_note,
            user_flag=t.user_flag,
            is_fee=t.is_fee,
            is_internal_transfer=t.is_internal_transfer,
            needs_review=t.needs_review,
            review_reasons=t.review_reasons or [],
        )


class TransactionPage(BaseModel):
    total: int
    items: list[TransactionOut]


@router.get("", response_model=TransactionPage)
def list_transactions(
    date_from: date | None = None,
    date_to: date | None = None,
    q: str | None = Query(None, max_length=100, description="Words in the description or merchant"),
    tx_type: str | None = None,
    category: str | None = None,
    direction: str | None = Query(None, pattern="^(in|out)$"),
    needs_review: bool | None = None,
    flagged: bool | None = Query(None, description="Only rows you flagged (true) or not flagged (false)"),
    category_source: str | None = Query(None, pattern="^(rule|model|user)$"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> TransactionPage:
    stmt = select(Transaction).where(Transaction.user_id == user.id)
    if date_from:
        stmt = stmt.where(Transaction.posting_date >= date_from)
    if date_to:
        stmt = stmt.where(Transaction.posting_date <= date_to)
    if q and q.strip():
        term = q.strip().lower()
        stmt = stmt.where(
            or_(
                Transaction.normalized_description.contains(term, autoescape=True),
                func.lower(Transaction.merchant).contains(term, autoescape=True),
            )
        )
    if tx_type:
        stmt = stmt.where(Transaction.tx_type == tx_type)
    if category:
        stmt = stmt.where(Transaction.category == category)
    if direction:
        stmt = stmt.where(Transaction.amount_cents > 0 if direction == "in" else Transaction.amount_cents < 0)
    if needs_review is not None:
        stmt = stmt.where(Transaction.needs_review == needs_review)
    if flagged is not None:
        stmt = stmt.where(Transaction.user_flag.is_not(None) if flagged else Transaction.user_flag.is_(None))
    if category_source:
        stmt = stmt.where(Transaction.category_source == category_source)
    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = session.scalars(
        stmt.order_by(Transaction.posting_date.desc(), Transaction.balance_cents, Transaction.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return TransactionPage(total=total, items=[TransactionOut.of(t) for t in rows])


def _owned(session: Session, user_id: str, transaction_id: str) -> Transaction:
    tx = session.scalar(select(Transaction).where(Transaction.id == transaction_id, Transaction.user_id == user_id))
    if tx is None:
        raise HTTPException(404, "Transaction not found")
    return tx


@router.get("/{transaction_id}")
def get_transaction(
    transaction_id: str,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """One transaction, the statements it came from, and every change made to it."""
    tx = _owned(session, user.id, transaction_id)
    sources = session.execute(
        select(
            ImportRecord.id,
            ImportRecord.filename,
            ImportRecord.source_type,
            ImportRecord.created_at,
            TransactionSource.source_row,
        )
        .join(TransactionSource, TransactionSource.import_id == ImportRecord.id)
        .where(TransactionSource.transaction_id == tx.id, ImportRecord.user_id == user.id)
        .order_by(ImportRecord.created_at)
    ).all()
    history = session.scalars(
        select(AuditLog)
        .where(AuditLog.user_id == user.id, AuditLog.entity == "transaction", AuditLog.entity_id == tx.id)
        .order_by(desc(AuditLog.created_at), desc(AuditLog.id))
    ).all()
    return {
        "transaction": TransactionOut.of(tx).model_dump(mode="json"),
        "original_description": tx.original_description,
        "best_source": tx.best_source,
        "sources": [
            {
                "import_id": s.id,
                "filename": s.filename,
                "source_type": s.source_type,
                "imported_at": s.created_at.isoformat(),
                "row": s.source_row,
            }
            for s in sources
        ],
        "history": [
            {"at": h.created_at.isoformat(), "action": h.action, "before": h.before, "after": h.after} for h in history
        ],
    }


class TransactionUpdate(BaseModel):
    category: str | None = None
    is_internal_transfer: bool | None = None
    note: str | None = Field(None, max_length=1000)
    flag: str | None = Field(None, pattern="^(suspicious|unfamiliar|none)$")
    mark_reviewed: bool | None = None


AUDITED = ("category", "category_source", "is_internal_transfer", "user_note", "user_flag", "needs_review")

# Review reasons that a user's own answer settles. Others (such as a possible duplicate) stay.
CATEGORY_QUESTIONS = ("Category could not be worked out", "category suggested by the learning model")
TRANSFER_QUESTIONS = ("is this a transfer between your own accounts",)


def _settle(tx: Transaction, questions: tuple[str, ...]) -> None:
    remaining = [r for r in (tx.review_reasons or []) if not any(q in r for q in questions)]
    if remaining != (tx.review_reasons or []):
        tx.review_reasons = remaining
        tx.needs_review = bool(remaining)


@router.patch("/{transaction_id}")
def update_transaction(
    transaction_id: str,
    body: TransactionUpdate,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    tx = _owned(session, user.id, transaction_id)
    before = {k: getattr(tx, k) for k in AUDITED}
    if body.category is not None:
        if body.category not in CATEGORIES:
            raise HTTPException(400, f"Unknown category '{body.category}'")
        tx.category, tx.category_source, tx.category_confidence = body.category, "user", 1.0
        _settle(tx, CATEGORY_QUESTIONS)
    if body.is_internal_transfer is not None:
        _settle(tx, TRANSFER_QUESTIONS)  # answering the question settles it, whichever way
    if body.is_internal_transfer is not None and body.is_internal_transfer != tx.is_internal_transfer:
        tx.is_internal_transfer = body.is_internal_transfer
        if body.is_internal_transfer:
            tx.category, tx.category_source, tx.category_confidence = "internal_transfer", "user", 1.0
            _settle(tx, CATEGORY_QUESTIONS)
        elif tx.category == "internal_transfer" and body.category is None:
            # No longer a move between own accounts: let the rules pick a category again.
            result = categorise(
                description=tx.description,
                merchant=tx.merchant,
                amount_cents=tx.amount_cents,
                tx_type=tx.tx_type,
                bank_category=tx.bank_category,
                is_internal_transfer=False,
                is_fee=tx.is_fee,
            )
            tx.category, tx.category_source, tx.category_confidence = result.category, "rule", result.confidence
    if body.note is not None:
        tx.user_note = body.note.strip() or None
    if body.flag is not None:
        tx.user_flag = None if body.flag == "none" else body.flag
    if body.mark_reviewed:
        tx.needs_review = False
    after = {k: getattr(tx, k) for k in AUDITED}
    if after != before:
        session.add(
            AuditLog(
                user_id=user.id, entity="transaction", entity_id=tx.id, action="update", before=before, after=after
            )
        )
    return {"id": tx.id, **after}
