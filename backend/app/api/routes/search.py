"""Search across your money, like a search engine for your statements.

Type a shop, a person, a category or a word from a description and get, at once:
who or what matched, how much went out and came in, when, and the newest matches.
A question ("how much did I spend on fuel?") is better answered by the analyst, so
the response says when the text looks like one.

This runs on your own data in this app only. Nothing here is sent to Claude.
"""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import false, func, or_, select
from sqlalchemy.orm import Session

from app.analytics.categories import CATEGORIES
from app.api.auth import CurrentUser, get_current_user
from app.db import get_session
from app.models import Transaction

router = APIRouter(prefix="/search", tags=["search"])
QUESTION = re.compile(
    r"\?\s*$|^(how|what|why|when|where|which|who|am|do|did|does|is|are|can|could|should|will|would|have|has)\b",
    re.IGNORECASE,
)
MAX_PAYEES = 8
MAX_RECENT = 10


def looks_like_question(text: str) -> bool:
    return bool(QUESTION.search(text.strip())) and len(text.split()) >= 3


class SearchIn(BaseModel):
    q: str = Field(min_length=2, max_length=100)


# POST, not GET: search terms are often people's names, and a URL ends up in host and proxy logs.
@router.post("")
def search(
    body: SearchIn,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    q = body.q
    term = " ".join(q.lower().split())
    categories = [k for k, c in CATEGORIES.items() if term in c.label.lower() or term == k]
    match = or_(
        Transaction.normalized_description.contains(term, autoescape=True),
        func.lower(Transaction.merchant).contains(term, autoescape=True),
        Transaction.category.in_(categories) if categories else false(),
    )
    base = select(Transaction).where(Transaction.user_id == user.id, match)
    totals = session.execute(
        select(
            func.count(),
            func.coalesce(func.sum(Transaction.amount_cents).filter(Transaction.amount_cents < 0), 0),
            func.coalesce(func.sum(Transaction.amount_cents).filter(Transaction.amount_cents > 0), 0),
            func.min(Transaction.posting_date),
            func.max(Transaction.posting_date),
        ).where(Transaction.user_id == user.id, match)
    ).one()
    payees = session.execute(
        select(
            Transaction.merchant,
            func.count(),
            func.coalesce(func.sum(Transaction.amount_cents).filter(Transaction.amount_cents < 0), 0),
            func.coalesce(func.sum(Transaction.amount_cents).filter(Transaction.amount_cents > 0), 0),
            func.max(Transaction.posting_date),
        )
        .where(Transaction.user_id == user.id, match)
        .group_by(Transaction.merchant)
        .order_by(func.count().desc())
        .limit(MAX_PAYEES)
    ).all()
    recent = session.scalars(base.order_by(Transaction.posting_date.desc()).limit(MAX_RECENT)).all()
    return {
        "query": q,
        "looks_like_question": looks_like_question(q),
        "matches": totals[0],
        "total_out": -int(totals[1]),
        "total_in": int(totals[2]),
        "first_date": totals[3].isoformat() if totals[3] else None,
        "last_date": totals[4].isoformat() if totals[4] else None,
        "categories": [{"key": k, "label": CATEGORIES[k].label} for k in categories],
        "payees": [
            {
                "name": name or "Unknown",
                "transactions": n,
                "total_out": -int(out),
                "total_in": int(inc),
                "last_date": last.isoformat() if last else None,
            }
            for name, n, out, inc, last in payees
        ],
        "recent": [
            {
                "id": t.id,
                "date": t.posting_date.isoformat(),
                "merchant": t.merchant or t.description,
                "amount_cents": t.amount_cents,
                "category": t.category,
                "label": CATEGORIES[t.category].label if t.category in CATEGORIES else t.category,
            }
            for t in recent
        ],
    }
