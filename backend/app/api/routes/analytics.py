"""Analytics endpoints. Every number is computed in code; every response explains itself."""

from __future__ import annotations

import re

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics import balances, behaviour, briefing, metrics, timeline
from app.analytics.categories import CATEGORIES, GROUPS
from app.analytics.frame import load_frame
from app.analytics.recategorise import recategorise
from app.api.auth import CurrentUser, get_current_user
from app.db import get_session
from app.models import Account, AnomalyFeedback

router = APIRouter(prefix="/analytics", tags=["analytics"])
DISCLAIMER = "Educational analysis only. Not financial, investment or tax advice. Estimates are labelled as such."
MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def _frame(user: CurrentUser, session: Session) -> pd.DataFrame:
    return load_frame(session, user.id)


def _wrap(data: dict) -> dict:
    return {**data, "disclaimer": DISCLAIMER}


def parse_period(value: str) -> list[str]:
    """'2026-01' or '2026-01:2026-03' -> list of months."""
    parts = value.split(":")
    if len(parts) not in (1, 2) or not all(MONTH_RE.match(p) for p in parts):
        raise HTTPException(400, f"Period '{value}' must look like 2026-01 or 2026-01:2026-03")
    start, end = pd.Period(parts[0], "M"), pd.Period(parts[-1], "M")
    if end < start:
        raise HTTPException(400, "Period end is before its start")
    if (end - start).n > 36:
        raise HTTPException(400, "A period can be at most 36 months")
    return [str(p) for p in pd.period_range(start, end, freq="M")]


@router.get("/categories")
def categories() -> dict:
    return {
        "groups": GROUPS,
        "categories": [
            {"key": c.key, "label": c.label, "group": c.group, "fixed": c.fixed} for c in CATEGORIES.values()
        ],
    }


@router.get("/monthly")
def monthly(user: CurrentUser = Depends(get_current_user), session: Session = Depends(get_session)) -> dict:
    df = _frame(user, session)
    rows = metrics.monthly_summary(df)
    return _wrap(
        {
            "months": rows,
            "explanation": "Each month shows money in, money spent, and what was left. Months marked partial "
            "are not fully covered by your statements, so compare them with care.",
        }
    )


@router.get("/overview")
def overview(
    months: int = Query(12, ge=3, le=60),
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    df = _frame(user, session)
    rows = metrics.monthly_summary(df)
    return _wrap(
        {
            "data_range": {
                "first": df["posting_date"].min().date().isoformat() if len(df) else None,
                "last": df["posting_date"].max().date().isoformat() if len(df) else None,
                "transactions": int(len(df)),
            },
            "income": metrics.income_analysis(df, rows, months),
            "spending": metrics.spending_analysis(df, rows, months),
            "health": metrics.financial_health(rows, df, min(months, 6)),
            "recent_months": rows[-months:],
        }
    )


@router.get("/income")
def income(
    months: int = Query(12, ge=1, le=60),
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    df = _frame(user, session)
    return _wrap(metrics.income_analysis(df, metrics.monthly_summary(df), months))


@router.get("/spending")
def spending(
    months: int = Query(12, ge=1, le=60),
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    df = _frame(user, session)
    return _wrap(metrics.spending_analysis(df, metrics.monthly_summary(df), months))


@router.get("/health")
def health(
    months: int = Query(6, ge=3, le=24),
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    df = _frame(user, session)
    return _wrap(metrics.financial_health(metrics.monthly_summary(df), df, months))


@router.get("/behaviour")
def behaviour_route(
    months: int = Query(6, ge=2, le=24),
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    df = _frame(user, session)
    return _wrap(behaviour.behaviour_signals(df, metrics.monthly_summary(df), months))


@router.get("/compare")
def compare(
    a: str = Query(..., description="Earlier period, e.g. 2026-01 or 2026-01:2026-03"),
    b: str = Query(..., description="Later period"),
    scope: str | None = Query(None, description="Category key, group key, 'food', 'transport' or 'all'"),
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    period_a, period_b = parse_period(a), parse_period(b)
    df = _frame(user, session)
    try:
        return _wrap(timeline.compare_periods(df, period_a, period_b, scope))
    except timeline.ScopeError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/trends")
def trends(
    months: int = Query(12, ge=2, le=60),
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    df = _frame(user, session)
    return _wrap(timeline.category_trends(df, metrics.monthly_summary(df), months))


@router.post("/recategorise")
def recategorise_route(user: CurrentUser = Depends(get_current_user), session: Session = Depends(get_session)) -> dict:
    changed = recategorise(session, user.id)
    return {"changed": changed, "explanation": "Category rules were re-applied. Your own corrections were kept."}


@router.get("/briefing")
def briefing_view(user: CurrentUser = Depends(get_current_user), session: Session = Depends(get_session)) -> dict:
    """What's new: a few plain findings about right now (see app/analytics/briefing.py)."""
    df = _frame(user, session)
    dismissed = set(
        session.scalars(
            select(AnomalyFeedback.anomaly_key).where(
                AnomalyFeedback.user_id == user.id, AnomalyFeedback.status == "dismissed"
            )
        )
    )
    return _wrap(briefing.briefing(df, metrics.monthly_summary(df), dismissed))


@router.get("/balances")
def balances_view(user: CurrentUser = Depends(get_current_user), session: Session = Depends(get_session)) -> dict:
    """The balance on your newest statement, per account, with month-end balances for a trend line."""
    df = _frame(user, session)
    accounts = {
        a.id: f"{a.bank.title()} account ending {a.account_mask[-4:]}"
        for a in session.scalars(select(Account).where(Account.user_id == user.id))
    }
    found = balances.account_balances(df, accounts)
    return _wrap(
        {"accounts": [{**a, "month_end": [{"month": m, "balance": v} for m, v in a["month_end"]]} for a in found]}
    )
