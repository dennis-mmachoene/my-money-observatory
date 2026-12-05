"""Recurring payments and income: subscriptions, debit orders, regular habits, salary.

Method (statistics, not ML): payments are grouped by merchant. A group is
recurring when it has at least three payments and the gaps between them are
regular, meaning most gaps sit close to one cadence (weekly, every two weeks,
monthly, every three months or yearly).

For each recurring item it reports:
- cadence and how regular it is (share of gaps that fit the cadence)
- usual amount, and whether the amount is fixed or varies
- the latest price change, if the amount moved and stayed moved
- the next expected date, and whether it still looks active or has stopped
- what it costs per month on average

"Today" is the last date in your statements, not the calendar date, so a
statement that is a few weeks old does not make everything look stopped.
"""

from __future__ import annotations

import re
import statistics

import pandas as pd

from app.ml.common import MIN, rands

CADENCES = [
    # name, days, tolerance in days
    ("weekly", 7, 2),
    ("fortnightly", 14, 3),
    ("monthly", 30.44, 5),
    ("quarterly", 91.3, 12),
    ("yearly", 365.25, 25),
]
MIN_REGULARITY = 0.7
FIXED_CV = 0.1
PRICE_CHANGE = 0.05
DIGITS = re.compile(r"\d+")
SPACES = re.compile(r"\s+")
EXCLUDED_CATEGORIES = {"internal_transfer"}


def merchant_key(merchant: str | None, description: str) -> str:
    text = (merchant or description or "").lower()
    text = DIGITS.sub("", text)
    return SPACES.sub(" ", text).strip(" .-*")


def _cadence(gaps: list[int]) -> tuple[str, float, float, float] | None:
    """Return (name, days, tolerance, regularity) for the best fitting cadence, if regular enough."""
    med = statistics.median(gaps)
    best = None
    for name, days, tol in CADENCES:
        if abs(med - days) > tol:
            continue
        regularity = sum(abs(g - days) <= tol for g in gaps) / len(gaps)
        if best is None or regularity > best[3]:
            best = (name, days, tol, regularity)
    return best if best and best[3] >= MIN_REGULARITY else None


def _one_per_day(g: pd.DataFrame) -> pd.DataFrame:
    """Several payments to one merchant on the same day count as one occurrence."""
    return g.groupby("posting_date", as_index=False).agg(
        amount=("abs_amount", "sum"), category=("category", "first"), label=("label", "first")
    )


def detect(df: pd.DataFrame) -> dict:
    if df.empty:
        return {"items": [], "as_of": None}
    as_of = df["posting_date"].max()
    data = df[~df["category"].isin(EXCLUDED_CATEGORIES)].copy()
    data["key"] = [merchant_key(m, d) for m, d in zip(data["merchant"], data["description"], strict=True)]
    data["direction"] = data["amount_cents"].map(lambda c: "in" if c > 0 else "out")
    data["abs_amount"] = data["amount_cents"].abs()
    items = []
    for (key, direction), g in data.groupby(["key", "direction"]):
        if not key:
            continue
        days = _one_per_day(g.sort_values("posting_date"))
        if len(days) < MIN.recurring_occurrences:
            continue
        dates = list(days["posting_date"])
        gaps = [(b - a).days for a, b in zip(dates, dates[1:], strict=False)]
        fit = _cadence(gaps)
        if fit is None:
            continue
        name, period, tol, regularity = fit
        items.append(_describe(key, direction, days, name, period, tol, regularity, as_of))
    items.sort(key=lambda i: (i["status"] != "active", i["direction"], -i["monthly_cost"]))
    active_out = [i for i in items if i["status"] == "active" and i["direction"] == "out"]
    return {
        "as_of": as_of.date().isoformat(),
        "items": items,
        "active_monthly_outgoing": sum(i["monthly_cost"] for i in active_out),
        "method": "Statistics: regular gaps between payments to the same merchant",
    }


def _describe(key, direction, days, name, period, tol, regularity, as_of) -> dict:
    amounts = [int(a) for a in days["amount"]]
    recent = amounts[-6:]
    usual = int(statistics.median(recent))
    mean = statistics.mean(recent)
    cv = statistics.pstdev(recent) / mean if mean else 0
    last_date = days["posting_date"].iloc[-1]
    next_expected = last_date + pd.Timedelta(days=round(period))
    stopped = as_of > next_expected + pd.Timedelta(days=max(2 * tol, period * 0.5))
    change = _price_change(amounts, list(days["posting_date"]))
    monthly_cost = int(round(usual * 30.44 / period))
    label = days["label"].iloc[-1]
    display = key.title()
    verb = "received" if direction == "in" else "paid"
    text = f"{display}: {verb} {name}, usually {rands(usual)} ({'fixed' if cv < FIXED_CV else 'varies'}). " + (
        f"It seems to have stopped: last seen {last_date.date().isoformat()}."
        if stopped
        else f"Next expected around {next_expected.date().isoformat()}."
    )
    if change:
        text += f" The amount changed from {rands(change['from'])} to {rands(change['to'])} on {change['date']}."
    return {
        "merchant": display,
        "direction": direction,
        "category": days["category"].iloc[-1],
        "label": label,
        "cadence": name,
        "regularity": round(regularity, 2),
        "occurrences": len(days),
        "first_seen": days["posting_date"].iloc[0].date().isoformat(),
        "last_seen": last_date.date().isoformat(),
        "next_expected": None if stopped else next_expected.date().isoformat(),
        "status": "stopped" if stopped else "active",
        "usual_amount": usual,
        "amount_type": "fixed" if cv < FIXED_CV else "variable",
        "kind": _kind(direction, cv, name),
        "monthly_cost": monthly_cost,
        "amount_change": change,
        "explanation": text,
    }


def _kind(direction: str, cv: float, cadence: str) -> str:
    if direction == "in":
        return "regular_income"
    if cv < FIXED_CV and cadence in {"monthly", "quarterly", "yearly"}:
        return "subscription_or_bill"
    return "habit"


def _price_change(amounts: list[int], dates: list[pd.Timestamp]) -> dict | None:
    """The latest lasting change in a steady amount.

    A change counts only when the two payments before it agree with each other
    (within 5%), it differs from them by more than 5%, and every payment after it
    agrees with the new amount. That separates a new price from a one-off.
    """

    def same(a: int, b: int) -> bool:
        return abs(a - b) <= PRICE_CHANGE * max(abs(a), abs(b), 1)

    for i in range(len(amounts) - 1, 1, -1):
        before, cur, after = amounts[i - 2 : i], amounts[i], amounts[i + 1 :]
        if same(*before) and not same(before[-1], cur) and all(same(cur, a) for a in after):
            return {"from": before[-1], "to": cur, "date": dates[i].date().isoformat()}
    return None
