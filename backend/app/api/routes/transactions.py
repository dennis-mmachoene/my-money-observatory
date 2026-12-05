"""Read access to transactions (the full explorer arrives in Phase 5)."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.categories import CATEGORIES
from app.api.auth import CurrentUser, get_current_user
from app.db import get_session
from app.models import AuditLog, Transaction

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
    user_note: str | None
    user_flag: str | None
    is_fee: bool
    is_internal_transfer: bool
    needs_review: bool
    review_reasons: list[str]


class TransactionPage(BaseModel):
    total: int
    items: list[TransactionOut]


@router.get("", response_model=TransactionPage)
def list_transactions(
    date_from: date | None = None,
    date_to: date | None = None,
    q: str | None = Query(None, max_length=100),
    tx_type: str | None = None,
    category: str | None = None,
    needs_review: bool | None = None,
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
    if q:
        stmt = stmt.where(Transaction.normalized_description.contains(q.lower()))
    if tx_type:
        stmt = stmt.where(Transaction.tx_type == tx_type)
    if category:
        stmt = stmt.where(Transaction.category == category)
    if needs_review is not None:
        stmt = stmt.where(Transaction.needs_review == needs_review)
    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = session.scalars(
        stmt.order_by(Transaction.posting_date.desc(), Transaction.balance_cents).limit(limit).offset(offset)
    ).all()
    items = [
        TransactionOut(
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
            user_note=t.user_note,
            user_flag=t.user_flag,
            is_fee=t.is_fee,
            is_internal_transfer=t.is_internal_transfer,
            needs_review=t.needs_review,
            review_reasons=t.review_reasons or [],
        )
        for t in rows
    ]
    return TransactionPage(total=total, items=items)


class TransactionUpdate(BaseModel):
    category: str | None = None
    is_internal_transfer: bool | None = None
    note: str | None = Field(None, max_length=1000)
    flag: str | None = Field(None, pattern="^(suspicious|unfamiliar|none)$")
    mark_reviewed: bool | None = None


AUDITED = ("category", "category_source", "is_internal_transfer", "user_note", "user_flag", "needs_review")


@router.patch("/{transaction_id}")
def update_transaction(
    transaction_id: str,
    body: TransactionUpdate,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    tx = session.scalar(select(Transaction).where(Transaction.id == transaction_id, Transaction.user_id == user.id))
    if tx is None:
        raise HTTPException(404, "Transaction not found")
    before = {k: getattr(tx, k) for k in AUDITED}
    if body.category is not None:
        if body.category not in CATEGORIES:
            raise HTTPException(400, f"Unknown category '{body.category}'")
        tx.category, tx.category_source, tx.category_confidence = body.category, "user", 1.0
    if body.is_internal_transfer is not None:
        tx.is_internal_transfer = body.is_internal_transfer
        if body.is_internal_transfer:
            tx.category, tx.category_source, tx.category_confidence = "internal_transfer", "user", 1.0
    if body.note is not None:
        tx.user_note = body.note or None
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
