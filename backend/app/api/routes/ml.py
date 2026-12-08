"""Machine learning and statistical model endpoints.

Every response names its method, says whether it had enough data, and explains
itself in plain words. Nothing here invents a number: if a model cannot run, the
response says why and what is needed.
"""

from __future__ import annotations

import re

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.analytics import metrics
from app.analytics.frame import load_frame
from app.api.auth import CurrentUser, get_current_user
from app.api.security import rate_limit
from app.config import get_settings
from app.db import get_session
from app.ml import anomalies, classifier, clusters, forecast, recurring, trends
from app.ml.common import MIN, rands
from app.models import AnomalyFeedback, AuditLog

router = APIRouter(prefix="/ml", tags=["ml"])
DISCLAIMER = (
    "Educational analysis only. Not financial, investment or tax advice. "
    "Forecasts and model outputs are estimates and can be wrong."
)
KEY_RE = re.compile(r"^(tx:[0-9a-f-]{1,36}|spike:[a-z_]{1,60}:\d{4}-\d{2})$")


def _wrap(data: dict) -> dict:
    return {**data, "disclaimer": DISCLAIMER}


def _data(user: CurrentUser, session: Session) -> tuple[pd.DataFrame, list[dict]]:
    df = load_frame(session, user.id)
    return df, metrics.monthly_summary(df)


@router.get("/status")
def status(user: CurrentUser = Depends(get_current_user), session: Session = Depends(get_session)) -> dict:
    """What each model needs, what you have, and whether it can run."""
    df, monthly = _data(user, session)
    complete = len(metrics.complete_months(monthly))
    in_a_row = len(metrics.consecutive_complete_months(monthly))
    outs = int(len(anomalies.outflows(df)))
    ts = classifier.training_set(session, user.id)
    run = classifier.last_run(session, user.id)

    def item(name: str, method: str, have: int, need: int, unit: str) -> dict:
        return {"name": name, "method": method, "have": have, "need": need, "unit": unit, "ready": have >= need}

    return _wrap(
        {
            "models": [
                item("Category learning", "ML", len(ts.rows), MIN.classifier_rows, "trusted examples"),
                item("Unusual payments (Isolation Forest)", "ML", outs, MIN.isolation_forest_rows, "payments"),
                item("Unusual payments (robust statistics)", "statistics", outs, MIN.robust_z_rows, "payments"),
                item("Recurring payments", "statistics", int(len(df)), MIN.recurring_occurrences, "transactions"),
                item("Forecast", "time series", in_a_row, MIN.forecast_months, "complete months in a row"),
                item("Month types", "ML", complete, MIN.cluster_months, "complete months"),
                item("Trends", "statistics", complete, MIN.trend_months, "complete months"),
            ],
            "classifier_last_run": None
            if run is None
            else {
                "status": run.status,
                "at": run.created_at.isoformat(),
                "samples": run.samples,
                "applied": run.applied,
                "metrics": run.metrics,
                "trigger": (run.metrics or {}).get("trigger", "manual"),
            },
            "user_corrections": sum(ts.from_user),
            "learns_automatically": get_settings().auto_learn,
        }
    )


@router.post("/categorise", dependencies=[Depends(rate_limit("training"))])
def categorise(
    dry_run: bool = Query(False, description="Score the model and list changes without saving them"),
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Train the category model on your data, test it, and use it only if it earns trust."""
    return _wrap(classifier.train_and_apply(session, user.id, dry_run=dry_run))


def _dismissed(session: Session, user_id: str) -> set[str]:
    return set(
        session.scalars(
            select(AnomalyFeedback.anomaly_key).where(
                AnomalyFeedback.user_id == user_id, AnomalyFeedback.status == "dismissed"
            )
        )
    )


@router.get("/anomalies")
def get_anomalies(
    days: int = Query(90, ge=7, le=3650),
    include_dismissed: bool = False,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    df, monthly = _data(user, session)
    if df.empty:
        return _wrap({"available": False, "transactions": [], "month_spikes": [], "explanation": "No data yet."})
    since = df["posting_date"].max() - pd.Timedelta(days=days)
    dismissed = set() if include_dismissed else _dismissed(session, user.id)
    known = recurring.detect(df)["items"]
    result = anomalies.detect(df, monthly, since, dismissed, recurring_items=known)
    n_tx, n_sp = len(result["transactions"]), len(result["month_spikes"])
    return _wrap(
        {
            "available": True,
            "window_days": days,
            "since": since.date().isoformat(),
            **result,
            "explanation": f"{n_tx} payments and {n_sp} months stood out in the last {days} days of your statements. "
            "Unusual does not mean wrong: it means worth a look. Payments flagged by two methods are marked strong. "
            "Dismiss anything you recognise and it will not be raised again.",
        }
    )


def _feedback(key: str, status: str | None, user: CurrentUser, session: Session) -> dict:
    if not KEY_RE.match(key):
        raise HTTPException(400, "Unknown anomaly key")
    existing = session.scalar(
        select(AnomalyFeedback).where(AnomalyFeedback.user_id == user.id, AnomalyFeedback.anomaly_key == key)
    )
    before = {"status": existing.status} if existing else None
    if status is None:
        session.execute(
            delete(AnomalyFeedback).where(AnomalyFeedback.user_id == user.id, AnomalyFeedback.anomaly_key == key)
        )
    elif existing:
        existing.status = status
    else:
        session.add(AnomalyFeedback(user_id=user.id, anomaly_key=key, status=status))
    session.add(
        AuditLog(
            user_id=user.id,
            entity="anomaly",
            entity_id=key,
            action="feedback",
            before=before,
            after={"status": status} if status else None,
        )
    )
    return {"key": key, "status": status or "open"}


@router.post("/anomalies/{key}/dismiss")
def dismiss(key: str, user: CurrentUser = Depends(get_current_user), session: Session = Depends(get_session)) -> dict:
    return _feedback(key, "dismissed", user, session)


@router.post("/anomalies/{key}/confirm")
def confirm(key: str, user: CurrentUser = Depends(get_current_user), session: Session = Depends(get_session)) -> dict:
    """Mark as genuinely unusual (kept in the list)."""
    return _feedback(key, "confirmed", user, session)


@router.delete("/anomalies/{key}/feedback")
def reset(key: str, user: CurrentUser = Depends(get_current_user), session: Session = Depends(get_session)) -> dict:
    return _feedback(key, None, user, session)


@router.get("/recurring")
def get_recurring(user: CurrentUser = Depends(get_current_user), session: Session = Depends(get_session)) -> dict:
    df = load_frame(session, user.id)
    result = recurring.detect(df)
    items = result["items"]
    active = [i for i in items if i["status"] == "active"]
    stopped = [i for i in items if i["status"] == "stopped"]
    total = result.get("active_monthly_outgoing", 0)
    text = (
        f"Found {len(active)} active and {len(stopped)} stopped recurring payments. "
        f"Active payments out cost about {rands(total)} a month on average."
        if items
        else "No recurring payments found yet. They need at least three regular payments to the same place."
    )
    return _wrap({"available": bool(items), **result, "explanation": text})


@router.get("/forecast")
def get_forecast(
    horizon: int = Query(3, ge=1, le=6),
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    _, monthly = _data(user, session)
    return _wrap(forecast.forecast(monthly, horizon))


@router.get("/clusters")
def get_clusters(user: CurrentUser = Depends(get_current_user), session: Session = Depends(get_session)) -> dict:
    _, monthly = _data(user, session)
    return _wrap(clusters.cluster_months(monthly))


@router.get("/trends")
def get_trends(
    months: int = Query(12, ge=6, le=60),
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    _, monthly = _data(user, session)
    return _wrap(trends.trends(monthly, months))
