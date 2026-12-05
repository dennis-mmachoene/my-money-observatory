"""Is income, spending or surplus really rising or falling, or is it just noise?

Method (statistics: linear regression with a significance test):
- For each series over the last N complete months (default 12, at least 6),
  fit a straight line through the monthly values.
- The slope says how much it changes per month on average.
- The p-value says how likely a slope that steep would be if there were no real
  trend. Only p below 0.05 counts as a clear trend; otherwise the answer is
  "no clear trend", even if the line tilts.
- R squared says how much of the month-to-month movement the line explains.

Direction is then judged: rising spending is a concern, rising income or
surplus is an improvement.
"""

from __future__ import annotations

from functools import partial

import numpy as np
from scipy import stats

from app.analytics.categories import GROUPS
from app.analytics.metrics import complete_months
from app.ml.common import MIN, rands, unavailable

METHOD = "Statistics: linear regression slope with a significance test (p < 0.05)"
P_VALUE = 0.05


def _group_spend(group: str, month: dict) -> int:
    return month["spending_by_group"].get(group, 0)


SERIES = {
    # key: (label, getter, higher_is_better)
    "income": ("Income", lambda m: m["income"], True),
    "spending": ("Spending", lambda m: m["spending"], False),
    "estimated_surplus": ("Estimated surplus", lambda m: m["estimated_surplus"], True),
    **{
        f"group:{g}": (GROUPS[g], partial(_group_spend, g), False)
        for g in ("essential", "obligation", "discretionary", "unclear", "fees")
    },
}


def trend(values: list[int]) -> dict:
    x = np.arange(len(values))
    y = np.array(values, dtype=float)
    if np.all(y == y[0]):
        return {"slope": 0, "p_value": 1.0, "r_squared": 0.0}
    r = stats.linregress(x, y)
    return {"slope": int(round(r.slope)), "p_value": round(float(r.pvalue), 4), "r_squared": round(r.rvalue**2, 2)}


def trends(monthly: list[dict], months: int = 12) -> dict:
    window = complete_months(monthly, months)
    if len(window) < MIN.trend_months:
        return unavailable(
            METHOD,
            f"You have {len(window)} complete months.",
            f"Trends need at least {MIN.trend_months} to tell a real change from normal ups and downs.",
        )
    items = []
    for key, (label, get, higher_better) in SERIES.items():
        values = [int(get(m)) for m in window]
        t = trend(values)
        mean = float(np.mean(values))
        clear = t["p_value"] < P_VALUE and t["slope"] != 0
        direction = ("rising" if t["slope"] > 0 else "falling") if clear else "no_clear_trend"
        rising = t["slope"] > 0
        verdict = "steady" if not clear else "improving" if rising == higher_better else "deteriorating"
        pct = round(100 * t["slope"] / abs(mean), 1) if mean else None
        if clear:
            text = (
                f"{label} has been {direction} by about {rands(abs(t['slope']))} a month"
                + (f" ({abs(pct)}% of a typical month)" if pct is not None else "")
                + f" over the last {len(window)} months. This is a clear trend (p = {t['p_value']})."
            )
        else:
            text = (
                f"{label} shows no clear trend over the last {len(window)} months; "
                "the changes look like normal ups and downs."
            )
        items.append(
            {
                "key": key,
                "label": label,
                **t,
                "monthly_change_pct": pct,
                "direction": direction,
                "verdict": verdict,
                "values": values,
                "months": [m["month"] for m in window],
                "explanation": text,
            }
        )
    clear_items = [i for i in items if i["direction"] != "no_clear_trend"]
    summary = (
        "No clear trends: things have been broadly steady."
        if not clear_items
        else "Clear trends: "
        + "; ".join(f"{i['label'].lower()} {i['direction']} ({i['verdict']})" for i in clear_items)
        + "."
    )
    return {"available": True, "method": METHOD, "months": len(window), "items": items, "explanation": summary}
