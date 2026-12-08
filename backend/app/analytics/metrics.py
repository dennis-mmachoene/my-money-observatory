"""Deterministic financial metrics.

Every transaction falls into exactly one bucket, so the numbers always add up:

    balance change = income - spending - invested - moved to own accounts

- income:    money received (salary, stipends, money from people, grants, interest...),
             excluding refunds and moves between your own accounts
- spending:  money spent, after refunds and reversals
- invested:  money sent to investing or trading platforms
- moved:     net money sent to your own other accounts (savings pockets etc.)

"Estimated surplus" is income minus spending. It is NOT the same as money you
actually saved; that is shown separately as invested + moved.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass

import pandas as pd

from app.analytics.categories import CATEGORIES, GROUPS
from app.analytics.frame import SPENDING_GROUPS
from app.etl.money import format_rands


def _sum(series: pd.Series) -> int:
    return int(series.sum()) if len(series) else 0


def _pct(part: float, whole: float) -> float | None:
    return round(100 * part / whole, 1) if whole else None


@dataclass
class Bucket:
    income: int
    refunds: int
    spending: int
    invested: int
    moved_to_own_accounts: int

    @property
    def surplus(self) -> int:
        return self.income - self.spending


def buckets(df: pd.DataFrame) -> Bucket:
    amt = df["amount_cents"]
    is_refund = df["category"] == "refund"
    income = _sum(amt[(df["group"] == "income") & ~is_refund])
    refunds = _sum(amt[is_refund])
    spending = -_sum(amt[df["group"].isin(SPENDING_GROUPS)]) - refunds
    invested = -_sum(amt[df["group"] == "saving"])
    moved = -_sum(amt[df["group"] == "transfer"])
    return Bucket(income, refunds, spending, invested, moved)


# Statements rarely line up to the day (a CSV starts at its first transaction), so uncovered stretches
# this short are treated as covered. A missing statement leaves a gap of weeks, which is still caught.
GAP_TOLERANCE_DAYS = 3


def _merge(intervals: list[tuple[pd.Timestamp, pd.Timestamp]]) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    out: list[tuple[pd.Timestamp, pd.Timestamp]] = []
    tolerance = pd.Timedelta(days=GAP_TOLERANCE_DAYS + 1)
    for start, end in sorted(intervals):
        if out and start <= out[-1][1] + tolerance:
            out[-1] = (out[-1][0], max(out[-1][1], end))
        else:
            out.append((start, end))
    return out


def coverage(df: pd.DataFrame) -> dict[str, list[tuple[pd.Timestamp, pd.Timestamp]]]:
    """Per account, the stretches of days your statements cover.

    Taken from each import's statement period (set by load_frame). Without that, each account's first
    and last transaction is used, which still copes with accounts that have shorter histories.
    """
    spans: dict[str, list[tuple[pd.Timestamp, pd.Timestamp]]] = {}
    imported = df.attrs.get("coverage")
    if imported:
        for account, start, end in imported:
            spans.setdefault(str(account), []).append((pd.Timestamp(start), pd.Timestamp(end)))
    else:
        accounts = df["account_id"].astype(object).where(df["account_id"].notna(), None)
        for account, dates in df["posting_date"].groupby(accounts.map(str)):
            spans.setdefault(account, []).append((dates.min(), dates.max()))
    return {a: _merge(v) for a, v in spans.items()}


def _covered_days(spans: list[tuple[pd.Timestamp, pd.Timestamp]], start: pd.Timestamp, end: pd.Timestamp) -> int:
    """Days of start..end inside the spans (short gaps were already bridged by _merge)."""
    days = 0
    for a, b in spans:
        lo, hi = max(a, start), min(b, end)
        if lo <= hi:
            days += (hi - lo).days + 1
    return days


def _month_coverage(
    spans_by_account: dict[str, list[tuple[pd.Timestamp, pd.Timestamp]]], start: pd.Timestamp, end: pd.Timestamp
) -> tuple[bool, int]:
    """(complete, days covered) for one month. Complete only when every account that was in use during
    the month covers all of it. An account is in use from its first covered day to its last."""
    length = (end - start).days + 1
    slack = pd.Timedelta(days=GAP_TOLERANCE_DAYS)
    worst = None
    for spans in spans_by_account.values():
        if spans[0][0] > end or spans[-1][1] < start:
            continue  # not opened yet, or closed before this month
        days = _covered_days(spans, start, end)
        # The very start of the history gets the same tolerance as gaps between statements (a CSV begins
        # at its first transaction). The end does not: the newest month must not look finished early.
        if spans[0][0] - slack <= start < spans[0][0]:
            days += (spans[0][0] - start).days
        worst = days if worst is None else min(worst, days)
    if worst is None:
        return False, 0
    return worst >= length, min(worst, length)


def monthly_summary(df: pd.DataFrame) -> list[dict]:
    """One row per calendar month in the data, with coverage information.

    A month is "partial" unless your statements cover every day of it, for every account in use
    then. Gaps between statements and accounts added later are both noticed.
    """
    if df.empty:
        return []
    spans = coverage(df)
    out = []
    for month, g in df.groupby("month", sort=True):
        period = pd.Period(month, "M")
        start, end = period.start_time.normalize(), period.end_time.normalize()
        complete, covered = _month_coverage(spans, start, end)
        partial = not complete
        b = buckets(g)
        spend = g[g["group"].isin(SPENDING_GROUPS)]
        by_group = {grp: -_sum(spend.loc[spend["group"] == grp, "amount_cents"]) for grp in SPENDING_GROUPS}
        income_g = g[(g["group"] == "income") & (g["category"] != "refund")]
        out.append(
            {
                "month": month,
                "partial": bool(partial),
                "days_with_data": int(covered),
                "income": b.income,
                "income_by_category": {
                    k: int(v) for k, v in income_g.groupby("category")["amount_cents"].sum().items()
                },
                "refunds": b.refunds,
                "spending": b.spending,
                "spending_by_group": by_group,
                "fees": by_group["fees"],
                "invested": b.invested,
                "moved_to_own_accounts": b.moved_to_own_accounts,
                "estimated_surplus": b.surplus,
                "estimated_savings_rate_pct": _pct(b.surplus, b.income) if b.income > 0 else None,
                "balance_change": _sum(g["amount_cents"]),
                "transactions": int(len(g)),
            }
        )
    return out


def complete_months(monthly: list[dict], n: int | None = None) -> list[dict]:
    full = [m for m in monthly if not m["partial"]]
    return full[-n:] if n else full


def consecutive_complete_months(monthly: list[dict]) -> list[dict]:
    """The newest run of complete months with no month missing in between. Time-series methods
    (forecasts, seasonal patterns) assume months follow on from each other."""
    run: list[dict] = []
    for m in complete_months(monthly):
        if run and pd.Period(m["month"], "M") != pd.Period(run[-1]["month"], "M") + 1:
            run = []
        run.append(m)
    return run


def income_analysis(df: pd.DataFrame, monthly: list[dict], months: int = 12) -> dict:
    window = complete_months(monthly, months)
    if not window:
        return {"available": False, "explanation": "There is not yet a complete month of data."}
    values = [m["income"] for m in window]
    avg = int(statistics.mean(values))
    cv = round(statistics.pstdev(values) / avg, 2) if avg > 0 and len(values) > 1 else None
    first_month = window[0]["month"]
    recent = df[(df["month"] >= first_month) & (df["month"] <= window[-1]["month"])]
    inc = recent[(recent["group"] == "income") & (recent["category"] != "refund") & (recent["amount_cents"] > 0)]
    total = _sum(inc["amount_cents"])
    by_source = [
        {"category": k, "label": CATEGORIES[k].label, "total": int(v), "share_pct": _pct(v, total)}
        for k, v in inc.groupby("category")["amount_cents"].sum().sort_values(ascending=False).items()
    ]
    top = inc.groupby("merchant")["amount_cents"].agg(["sum", "count"]).sort_values("sum", ascending=False).head(8)
    payers = [{"payer": k, "total": int(r["sum"]), "payments": int(r["count"])} for k, r in top.iterrows()]
    salary = next((s for s in by_source if s["category"] == "salary"), None)
    half = len(values) // 2
    trend = None
    if half >= 2:
        before, after = statistics.mean(values[:half]), statistics.mean(values[half:])
        trend = _pct(after - before, before) if before else None

    if cv is None:
        steadiness = "There is too little data to judge how steady it is."
    elif cv < 0.15:
        steadiness = "It is very steady from month to month."
    elif cv < 0.4:
        steadiness = "It moves up and down somewhat from month to month."
    else:
        steadiness = "It changes a lot from month to month, which makes planning harder."
    salary_line = (
        f" Salary made up {salary['share_pct']}% of it."
        if salary
        else " None of it was recognised as salary; correct any payment that is in fact your salary."
    )
    explanation = (
        f"Over the last {len(window)} complete months you received on average {format_rands(avg)} a month. "
        f"{steadiness}{salary_line}"
    )
    return {
        "available": True,
        "months": [m["month"] for m in window],
        "average_monthly": avg,
        "median_monthly": int(statistics.median(values)),
        "variation_coefficient": cv,
        "trend_pct": trend,
        "by_source": by_source,
        "top_payers": payers,
        "explanation": explanation,
    }


def spending_analysis(df: pd.DataFrame, monthly: list[dict], months: int = 12) -> dict:
    window = complete_months(monthly, months)
    if not window:
        return {"available": False, "explanation": "There is not yet a complete month of data."}
    lo, hi = window[0]["month"], window[-1]["month"]
    part = df[(df["month"] >= lo) & (df["month"] <= hi)]
    spend = part[part["group"].isin(SPENDING_GROUPS)]
    gross = -_sum(spend["amount_cents"])
    days = sum(m["days_with_data"] for m in window)
    by_cat = (-spend.groupby("category")["amount_cents"].sum()).sort_values(ascending=False)
    categories = [
        {
            "category": k,
            "label": CATEGORIES[k].label,
            "group": CATEGORIES[k].group,
            "total": int(v),
            "monthly_average": int(v / len(window)),
            "share_pct": _pct(v, gross),
        }
        for k, v in by_cat.items()
        if v > 0
    ]
    by_group = [
        {"group": g, "label": GROUPS[g], "total": int(v), "share_pct": _pct(v, gross)}
        for g, v in (-spend.groupby("group")["amount_cents"].sum()).sort_values(ascending=False).items()
        if v > 0
    ]
    outflow = spend[spend["amount_cents"] < 0]
    merch = outflow.groupby("merchant").agg(total=("amount_cents", "sum"), count=("amount_cents", "count"))
    merch["total"] = -merch["total"]
    merchants = [
        {"merchant": k, "total": int(r.total), "transactions": int(r["count"])}
        for k, r in merch.sort_values("total", ascending=False).head(15).iterrows()
    ]
    last, prev = (window[-1], window[-2]) if len(window) >= 2 else (window[-1], None)
    mom = _pct(last["spending"] - prev["spending"], prev["spending"]) if prev and prev["spending"] else None
    avg = int(statistics.mean(m["spending"] for m in window))
    top = categories[0] if categories else None
    explanation = (
        f"Over the last {len(window)} complete months you spent on average {format_rands(avg)} a month, "
        f"about {format_rands(int(gross / days)) if days else 'R0.00'} a day."
        + (f" Your biggest category was {top['label'].lower()} at {top['share_pct']}% of spending." if top else "")
        + (
            f" In {last['month']} you spent {abs(mom)}% {'more' if mom > 0 else 'less'} than in {prev['month']}."
            if mom is not None
            else ""
        )
    )
    return {
        "available": True,
        "months": [m["month"] for m in window],
        "average_monthly": avg,
        "daily_average": int(gross / days) if days else 0,
        "month_on_month_pct": mom,
        "by_group": by_group,
        "by_category": categories,
        "top_merchants": merchants,
        "explanation": explanation,
    }


def financial_health(monthly: list[dict], df: pd.DataFrame, months: int = 6) -> dict:
    window = complete_months(monthly, months)
    if len(window) < 3:
        return {"available": False, "explanation": "At least three complete months are needed for health indicators."}
    income = sum(m["income"] for m in window)
    spending = sum(m["spending"] for m in window)
    lo, hi = window[0]["month"], window[-1]["month"]
    part = df[(df["month"] >= lo) & (df["month"] <= hi)]
    spend = part[part["group"].isin(SPENDING_GROUPS)]
    fixed = -_sum(spend.loc[spend["fixed"] | (spend["tx_type"] == "debit_order"), "amount_cents"])
    discretionary = -_sum(spend.loc[spend["group"] == "discretionary", "amount_cents"])
    surplus_months = sum(1 for m in window if m["estimated_surplus"] > 0)
    invested = sum(m["invested"] for m in window)
    moved = sum(m["moved_to_own_accounts"] for m in window)
    rate = _pct(income - spending, income)
    ratio = round(income / spending, 2) if spending else None

    lines = [
        f"In the last {len(window)} complete months you received {format_rands(income)} "
        f"and spent {format_rands(spending)}.",
    ]
    if rate is not None:
        lines.append(
            f"That leaves an estimated surplus of {rate}% of income. This is an estimate: it is what was left over, "
            "not what you deliberately saved."
        )
    lines.append(
        f"You actually moved {format_rands(moved)} to your own other accounts and "
        f"{format_rands(invested)} to investing platforms in that time."
    )
    lines.append(f"You ended {surplus_months} of {len(window)} months with more coming in than going out.")
    return {
        "available": True,
        "months": [m["month"] for m in window],
        "income_to_expense_ratio": ratio,
        "estimated_savings_rate_pct": rate,
        "average_monthly_surplus": int((income - spending) / len(window)),
        "surplus_months": surplus_months,
        "fixed_expense_ratio_pct": _pct(fixed, income),
        "discretionary_ratio_pct": _pct(discretionary, income),
        "actually_moved_to_own_accounts": moved,
        "actually_invested": invested,
        "emergency_fund": {
            "available": False,
            "reason": "Only your main account is imported, so savings balances held elsewhere are not visible yet.",
        },
        "explanation": " ".join(lines),
        "disclaimer": "Educational analysis only, not financial advice.",
    }
