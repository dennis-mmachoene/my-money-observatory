"""Loads a user's transactions into a pandas DataFrame for analysis.

Money stays in integer cents (int64) so sums are exact. Conversion to rands
happens only when results are presented.
"""

from __future__ import annotations

from datetime import date

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.categories import CATEGORIES, group_of
from app.models import ImportRecord, Transaction

COLUMNS = [
    "id",
    "posting_date",
    "transaction_at",
    "description",
    "merchant",
    "amount_cents",
    "balance_cents",
    "tx_type",
    "category",
    "is_fee",
    "is_internal_transfer",
    "account_id",
]


def load_frame(session: Session, user_id: str, start: date | None = None, end: date | None = None) -> pd.DataFrame:
    stmt = select(*[getattr(Transaction, c) for c in COLUMNS]).where(Transaction.user_id == user_id)
    if start:
        stmt = stmt.where(Transaction.posting_date >= start)
    if end:
        stmt = stmt.where(Transaction.posting_date <= end)
    rows = session.execute(stmt.order_by(Transaction.posting_date)).all()
    df = prepare(pd.DataFrame(rows, columns=COLUMNS))
    # Which days your statements cover, per account: used to tell complete months from partial ones.
    periods = session.execute(
        select(ImportRecord.account_id, ImportRecord.period_start, ImportRecord.period_end).where(
            ImportRecord.user_id == user_id,
            ImportRecord.status == "completed",
            ImportRecord.period_start.is_not(None),
            ImportRecord.period_end.is_not(None),
        )
    ).all()
    df.attrs["coverage"] = [(a, s, e) for a, s, e in periods]
    return df


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    """Add derived columns. Works on an empty frame too."""
    if df.empty:
        df = pd.DataFrame(columns=COLUMNS)
    df = df.copy()
    df["posting_date"] = pd.to_datetime(df["posting_date"])
    df["amount_cents"] = df["amount_cents"].astype("int64")
    df["category"] = df["category"].fillna("uncategorised")
    df["group"] = df["category"].map(group_of)
    df["label"] = df["category"].map(lambda c: CATEGORIES[c].label if c in CATEGORIES else c)
    df["fixed"] = df["category"].map(lambda c: CATEGORIES[c].fixed if c in CATEGORIES else False)
    df["month"] = df["posting_date"].dt.to_period("M").astype(str)
    # Screens fall back to the description when no payee was found. The AI never gets it (see
    # app/ai/privacy.py), so remember which rows were filled in.
    df["merchant_missing"] = df["merchant"].isna() | (df["merchant"].astype(object) == "")
    df["merchant"] = df["merchant"].where(~df["merchant_missing"], df["description"])
    if "account_id" not in df:
        df["account_id"] = None
    return df


SPENDING_GROUPS = ("essential", "obligation", "discretionary", "unclear", "fees")


def spending_rows(df: pd.DataFrame) -> pd.DataFrame:
    """Money spent: outflows in spending groups. Refunds are handled separately."""
    return df[df["group"].isin(SPENDING_GROUPS) & (df["amount_cents"] < 0)]


def income_rows(df: pd.DataFrame) -> pd.DataFrame:
    """Money received, excluding refunds and moves between own accounts."""
    return df[(df["group"] == "income") & (df["category"] != "refund") & (df["amount_cents"] > 0)]
