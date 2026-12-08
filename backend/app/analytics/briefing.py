"""What's going on with your money right now: a short briefing.

Used by the Home screen ("What's new") and by the analyst (its `briefing` tool),
so both say the same thing. Everything here is counted from your transactions;
nothing is guessed. Each item says what it is, in plain words, with the figures.

Items, most useful first:
  * stale data: your newest transaction is old, so a newer statement would help
  * this month so far: spending to date against what you usually spend by this day
  * coming up: regular payments expected in the next two weeks
  * what changed: the category that moved most last month against the months before
  * worth a look: recent unusual payments
"""

from __future__ import annotations

import statistics
from datetime import date

import pandas as pd

from app.analytics import metrics
from app.analytics.frame import spending_rows
from app.etl.money import format_rands
from app.ml import anomalies, recurring

STALE_DAYS = 21
UPCOMING_DAYS = 14
CHANGE_MIN_CENTS = 20_000  # R200: smaller moves are noise
CHANGE_MIN_PCT = 25
UNUSUAL_DAYS = 30
BASELINE_MONTHS = 3


def _item(kind: str, title: str, text: str, link: str | None = None, **figures) -> dict:
    return {"kind": kind, "title": title, "text": text, "link": link, **figures}


def _stale(df: pd.DataFrame, today: date) -> dict | None:
    latest = df["posting_date"].max().date()
    days = (today - latest).days
    if days < STALE_DAYS:
        return None
    return _item(
        "stale",
        f"Your newest transaction is from {latest.day} {latest.strftime('%B %Y')}",
        f"That is {days} days ago. Add a newer statement to see what has happened since.",
        "/upload",
        days=days,
    )


def _month_so_far(df: pd.DataFrame, monthly: list[dict]) -> dict | None:
    latest = df["posting_date"].max()
    month = latest.to_period("M")
    day = latest.day
    spend = spending_rows(df)
    full = metrics.complete_months(monthly, 6)
    if not full:
        return None
    so_far = -int(spend.loc[spend["posting_date"].dt.to_period("M") == month, "amount_cents"].sum())
    usual = []
    for m in full:
        p = pd.Period(m["month"], "M")
        rows = spend[(spend["posting_date"].dt.to_period("M") == p) & (spend["posting_date"].dt.day <= day)]
        usual.append(-int(rows["amount_cents"].sum()))
    typical = int(statistics.median(usual))
    if typical <= 0:
        return None
    diff = so_far - typical
    pct = round(100 * diff / typical)
    if abs(pct) < 10:
        verdict = "about the same as usual"
    elif diff > 0:
        verdict = f"{format_rands(diff)} more than usual ({pct}% higher)"
    else:
        verdict = f"{format_rands(-diff)} less than usual ({-pct}% lower)"
    return _item(
        "month",
        f"{month.strftime('%B')} so far",
        f"By day {day} you have spent {format_rands(so_far)}. In your last {len(full)} complete months you had "
        f"usually spent {format_rands(typical)} by this day, so this is {verdict}.",
        "/spending",
        spent=so_far,
        typical=typical,
        change_pct=pct,
    )


def _upcoming(df: pd.DataFrame, rec: list[dict]) -> dict | None:
    latest = df["posting_date"].max()
    end = latest + pd.Timedelta(days=UPCOMING_DAYS)
    due = [
        i
        for i in rec
        if i["status"] == "active"
        and i["direction"] == "out"
        and i.get("next_expected")
        and latest < pd.Timestamp(i["next_expected"]) <= end
    ]
    if not due:
        return None
    due.sort(key=lambda i: i["next_expected"])
    total = sum(int(i["usual_amount"]) for i in due)
    names = ", ".join(f"{i.get('merchant') or i['label']} ({format_rands(i['usual_amount'])})" for i in due[:4])
    more = f" and {len(due) - 4} more" if len(due) > 4 else ""
    return _item(
        "upcoming",
        f"{len(due)} regular payment{'s' if len(due) != 1 else ''} due in the next two weeks",
        f"About {format_rands(total)} in total: {names}{more}.",
        "/patterns",
        total=total,
        items=[
            {"name": i.get("merchant") or i["label"], "amount": i["usual_amount"], "date": i["next_expected"]}
            for i in due
        ],
    )


def _change(df: pd.DataFrame, monthly: list[dict]) -> dict | None:
    full = metrics.complete_months(monthly, BASELINE_MONTHS + 1)
    if len(full) < BASELINE_MONTHS + 1:
        return None
    last, before = full[-1]["month"], [m["month"] for m in full[:-1]]
    spend = spending_rows(df)
    by = spend.assign(spent=-spend["amount_cents"]).pivot_table(
        index="label", columns="month", values="spent", aggfunc="sum", fill_value=0
    )
    if last not in by.columns:
        return None
    base = by.reindex(columns=before, fill_value=0).mean(axis=1)
    diff = (by[last] - base).sort_values()
    best = None
    for label in (diff.index[-1], diff.index[0]):
        d, b = float(diff[label]), float(base[label])
        big = abs(d) >= CHANGE_MIN_CENTS and b > 0 and abs(100 * d / b) >= CHANGE_MIN_PCT
        if big and (best is None or abs(d) > abs(best[1])):
            best = (label, d, b)
    if best is None:
        return None
    label, d, b = best[0], int(round(best[1])), int(round(best[2]))
    spent = int(by.loc[label, last])
    word = "more" if d > 0 else "less"
    month_name = pd.Period(last, "M").strftime("%B")
    return _item(
        "change",
        f"{label}: {format_rands(abs(d))} {word} in {month_name}",
        f"You spent {format_rands(spent)} on {label.lower()} in {month_name}, against an average of "
        f"{format_rands(b)} in the {len(before)} months before.",
        "/spending",
        category=label,
        month=last,
        spent=spent,
        average=b,
    )


def _unusual(df: pd.DataFrame, monthly: list[dict], rec: list[dict], dismissed: set[str]) -> dict | None:
    since = df["posting_date"].max() - pd.Timedelta(days=UNUSUAL_DAYS)
    found = anomalies.detect(df, monthly, since, dismissed, recurring_items=rec)["transactions"]
    if not found:
        return None
    top = found[0]
    return _item(
        "unusual",
        f"{len(found)} payment{'s' if len(found) != 1 else ''} worth a look this past month",
        f"The biggest stand-out: {format_rands(abs(int(top['amount'])))} to {top['merchant']} on {top['date']}.",
        "/patterns",
        count=len(found),
    )


def briefing(df: pd.DataFrame, monthly: list[dict], dismissed: set[str], today: date | None = None) -> dict:
    if df.empty:
        return {"items": [], "as_of": None}
    rec = recurring.detect(df)["items"]
    parts = (
        _stale(df, today or date.today()),
        _month_so_far(df, monthly),
        _upcoming(df, rec),
        _change(df, monthly),
        _unusual(df, monthly, rec, dismissed),
    )
    return {"as_of": df["posting_date"].max().date().isoformat(), "items": [p for p in parts if p]}
