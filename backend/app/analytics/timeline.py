"""The behaviour timeline: what changed between two periods, and why.

Turns "you spent R4,000 on food" into "you spent R2,100 on food in January;
by April it was R4,000, mainly because of takeaways, which are now 62% of it".
"""

from __future__ import annotations

import pandas as pd

from app.analytics.categories import CATEGORIES, GROUPS
from app.analytics.frame import SPENDING_GROUPS
from app.etl.money import format_rands as R

ALIASES: dict[str, tuple[str, ...]] = {
    "food": ("groceries", "takeaways", "restaurants"),
    "transport": ("ride_hailing", "public_transport", "fuel"),
    "going_out": ("alcohol", "going_out", "restaurants"),
}


class ScopeError(ValueError):
    pass


def resolve_scope(scope: str | None) -> tuple[str, tuple[str, ...] | None]:
    """Returns (label, categories) for a scope; categories None means all spending."""
    if not scope or scope == "all":
        return "all spending", None
    if scope in ALIASES:
        return scope.replace("_", " "), ALIASES[scope]
    if scope in GROUPS:
        return GROUPS[scope].lower(), tuple(k for k, c in CATEGORIES.items() if c.group == scope)
    if scope in CATEGORIES:
        return CATEGORIES[scope].label.lower(), (scope,)
    raise ScopeError(f"Unknown scope '{scope}'. Use a category, a group, 'food', 'transport' or 'all'.")


def _period_label(months: list[str]) -> str:
    def name(m: str) -> str:
        return pd.Period(m, "M").strftime("%B %Y")

    return name(months[0]) if len(months) == 1 else f"{name(months[0])} to {name(months[-1])}"


def compare_periods(df: pd.DataFrame, period_a: list[str], period_b: list[str], scope: str | None = None) -> dict:
    label, cats = resolve_scope(scope)
    spend = df[df["group"].isin(SPENDING_GROUPS)]
    if cats is not None:
        spend = spend[spend["category"].isin(cats)]

    def stats(months: list[str]) -> tuple[int, pd.Series, pd.Series, int]:
        part = spend[spend["month"].isin(months)]
        total = -int(part["amount_cents"].sum())
        by_cat = -part.groupby("category")["amount_cents"].sum()
        by_merchant = -part[part["amount_cents"] < 0].groupby("merchant")["amount_cents"].sum()
        return total, by_cat, by_merchant, int((part["amount_cents"] < 0).sum())

    a_total, a_cat, a_merch, a_n = stats(period_a)
    b_total, b_cat, b_merch, b_n = stats(period_b)
    # Compare monthly averages so periods of different length are fair.
    a_avg = a_total / max(len(period_a), 1)
    b_avg = b_total / max(len(period_b), 1)
    change = b_avg - a_avg
    pct = round(100 * change / a_avg, 1) if a_avg else None

    cats_all = sorted(set(a_cat.index) | set(b_cat.index))
    breakdown = []
    for c in cats_all:
        av = float(a_cat.get(c, 0)) / len(period_a)
        bv = float(b_cat.get(c, 0)) / len(period_b)
        breakdown.append(
            {
                "category": c,
                "label": CATEGORIES[c].label if c in CATEGORIES else c,
                "a_monthly": int(av),
                "b_monthly": int(bv),
                "change": int(bv - av),
                "b_share_pct": round(100 * bv / b_avg, 1) if b_avg else None,
            }
        )
    breakdown.sort(key=lambda r: abs(r["change"]), reverse=True)

    merchants = []
    for m in set(a_merch.index) | set(b_merch.index):
        av = float(a_merch.get(m, 0)) / len(period_a)
        bv = float(b_merch.get(m, 0)) / len(period_b)
        merchants.append({"merchant": m, "a_monthly": int(av), "b_monthly": int(bv), "change": int(bv - av)})
    merchants.sort(key=lambda r: abs(r["change"]), reverse=True)

    a_name, b_name = _period_label(period_a), _period_label(period_b)
    per = " a month" if len(period_a) > 1 or len(period_b) > 1 else ""
    if not a_total and not b_total:
        sentence = f"There was no {label} in either period."
    else:
        direction = "rose" if change > 0 else "fell" if change < 0 else "stayed"
        sentence = (
            f"You spent {R(int(a_avg))}{per} on {label} in {a_name}. "
            f"In {b_name} this {direction} to {R(int(b_avg))}{per}" + (f" ({pct:+}%)." if pct is not None else ".")
        )
        driver = breakdown[0] if breakdown and len(breakdown) > 1 else None
        if driver and driver["change"] and abs(driver["change"]) >= abs(change) * 0.3:
            sentence += (
                f" The biggest change came from {driver['label'].lower()}, which "
                f"{'grew' if driver['change'] > 0 else 'shrank'} by {R(abs(driver['change']))}{per}"
                + (f" and now makes up {driver['b_share_pct']}% of it." if driver["b_share_pct"] else ".")
            )
        top_m = next((m for m in merchants if m["change"]), None)
        if top_m and abs(top_m["change"]) >= 5000:
            sentence += (
                f" The merchant that changed most was {top_m['merchant']} "
                f"({R(top_m['a_monthly'])} to {R(top_m['b_monthly'])}{per})."
            )
        if b_n and a_n:
            sentence += f" Number of purchases: {a_n} then {b_n}."

    return {
        "scope": scope or "all",
        "scope_label": label,
        "period_a": period_a,
        "period_b": period_b,
        "a_monthly_average": int(a_avg),
        "b_monthly_average": int(b_avg),
        "change": int(change),
        "change_pct": pct,
        "by_category": breakdown[:10],
        "top_merchant_changes": merchants[:10],
        "explanation": sentence,
        "note": "Correlation is not cause: a change in a category shows what moved, not why.",
    }


def category_trends(df: pd.DataFrame, monthly: list[dict], months: int = 12) -> dict:
    """Monthly spend per category, for timeline charts."""
    keep = [m["month"] for m in monthly][-months:]
    spend = df[df["group"].isin(SPENDING_GROUPS) & df["month"].isin(keep)]
    table = (
        -spend.pivot_table(index="month", columns="category", values="amount_cents", aggfunc="sum", fill_value=0)
    ).reindex(keep, fill_value=0)
    return {
        "months": keep,
        "partial_months": [m["month"] for m in monthly if m["partial"] and m["month"] in keep],
        "series": {c: [int(v) for v in table[c].tolist()] for c in table.columns},
        "labels": {c: CATEGORIES[c].label for c in table.columns if c in CATEGORIES},
    }
