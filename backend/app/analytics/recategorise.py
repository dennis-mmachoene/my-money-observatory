"""Re-apply category rules to stored transactions (after the rules improve).

Rows the user corrected one by one are never touched. The built-in rules run
first, then the user's own rules are applied on top, so they keep winning.
"""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.analytics.categories import categorise
from app.analytics.rules import apply_rules
from app.models import Transaction


def recategorise(session: Session, user_id: str) -> int:
    changed = 0
    rows = session.scalars(
        select(Transaction).where(
            Transaction.user_id == user_id,
            or_(Transaction.category_source.is_(None), Transaction.category_source.not_in(("user", "user_rule"))),
        )
    )
    for tx in rows:
        result = categorise(
            description=tx.description,
            merchant=tx.merchant,
            amount_cents=tx.amount_cents,
            tx_type=tx.tx_type,
            bank_category=tx.bank_category,
            is_internal_transfer=tx.is_internal_transfer,
            is_fee=tx.is_fee,
        )
        if (tx.category, tx.category_confidence) != (result.category, result.confidence):
            tx.category = result.category
            tx.category_source = result.source
            tx.category_confidence = result.confidence
            changed += 1
    session.flush()
    return changed + apply_rules(session, user_id)
