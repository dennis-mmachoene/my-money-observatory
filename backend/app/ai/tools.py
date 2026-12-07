"""Tools the analyst can call. All maths happens here, never in the model.

Each tool reads the person's own data through the same analytics and models the
dashboard uses, and returns a small JSON result:
  * every amount is a ready-formatted string ("R1 234.56"), so the model can
    quote it instead of calculating
  * every result says what kind of finding it is ("basis"): actual, calculated,
    statistical, machine learning or estimate
  * people appear only as aliases ("Person 3"); see privacy.py
  * raw statement descriptions are never included

Every rand amount in a result is remembered, so the answer can be checked
against them afterwards (see agent.verify_figures).
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from app.ai.privacy import Aliases
from app.analytics import behaviour, metrics, timeline
from app.analytics.categories import CATEGORIES, GROUPS
from app.analytics.frame import SPENDING_GROUPS, income_rows, spending_rows
from app.etl.money import format_rands
from app.ml import anomalies, forecast, recurring

# A rand amount as written in text: R1 234.56, R1,234.56, R1234.56, R 500 or R20.
RAND_RE = re.compile(r"-?R ?(?:\d{1,3}(?:[ \u00a0,]\d{3})+|\d+)(?:\.\d{2})?(?!\d)")
MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
MAX_ROWS = 25
MAX_PERIOD_MONTHS = 36

# Keys whose integer values are cents, in results borrowed from the dashboard's analytics.
MONEY_KEYS = {
    "total", "average_monthly", "median_monthly", "daily_average", "income", "spending", "refunds", "invested",
    "moved_to_own_accounts", "estimated_surplus", "balance_change", "fees", "a_monthly_average",
    "b_monthly_average", "change", "a_monthly", "b_monthly", "usual_amount", "monthly_cost", "average",
    "food_total", "eating_out", "active_monthly_outgoing", "amount", "typical", "expected", "low", "high",
    "average_monthly_surplus", "actually_invested", "actually_moved_to_own_accounts", "average_backtest_error",
    "under_r200_total",
}  # fmt: skip
# Keys holding a {name: cents} table.
MONEY_TABLES = {"spending_by_group", "income_by_category"}


class ToolError(Exception):
    """A problem the model can fix, such as a badly written month. The message is shown to it."""


@dataclass
class Context:
    df: pd.DataFrame
    aliases: Aliases
    dismissed: set[str] = field(default_factory=set)
    figures: set[str] = field(default_factory=set)
    calls: list[str] = field(default_factory=list)
    _monthly: list[dict] | None = None

    @property
    def monthly(self) -> list[dict]:
        if self._monthly is None:
            self._monthly = metrics.monthly_summary(self.df)
        return self._monthly


def rand(cents: int | float) -> str:
    return format_rands(int(round(cents)))


def money(value: Any, key: str | None = None) -> Any:
    """Turn cents into "R1 234.56" wherever the key says the value is money."""
    if isinstance(value, dict):
        if key in MONEY_TABLES:
            return {k: rand(v) if isinstance(v, int | float) else v for k, v in value.items()}
        return {k: money(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [money(v, key) for v in value]
    if key in MONEY_KEYS and isinstance(value, int | float) and not isinstance(value, bool):
        return rand(value)
    return value


# ---------------------------------------------------------------- inputs


def _months_between(start: str, end: str) -> list[str]:
    a, b = pd.Period(start, "M"), pd.Period(end, "M")
    if b < a:
        raise ToolError(f"The period ends ({end}) before it starts ({start}).")
    if (b - a).n >= MAX_PERIOD_MONTHS:
        raise ToolError(f"A period can be at most {MAX_PERIOD_MONTHS} months.")
    return [str(p) for p in pd.period_range(a, b, freq="M")]


def parse_period(value: str | None, ctx: Context, default_months: int = 3) -> list[str]:
    """'2026-01' or '2026-01:2026-03'. Default: the last few complete months."""
    if not value:
        full = metrics.complete_months(ctx.monthly, default_months)
        if not full:
            months = sorted(ctx.df["month"].unique())
            return months[-default_months:]
        return [m["month"] for m in full]
    parts = str(value).strip().split(":")
    if len(parts) not in (1, 2) or not all(MONTH_RE.match(p) for p in parts):
        raise ToolError(f"Period '{value}' must look like 2026-01 or 2026-01:2026-03.")
    return _months_between(parts[0], parts[-1])


def _category(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    if value not in CATEGORIES:
        raise ToolError(f"Unknown category '{value}'. Use one of the listed category keys.")
    return value


def _int(value: Any, low: int, high: int, default: int) -> int:
    if value is None:
        return default
    try:
        n = int(value)
    except (TypeError, ValueError) as exc:
        raise ToolError(f"Expected a whole number between {low} and {high}.") from exc
    return max(low, min(high, n))


def _period_info(months: list[str], ctx: Context) -> dict:
    partial = [m["month"] for m in ctx.monthly if m["month"] in months and m["partial"]]
    have = set(ctx.df["month"].unique())
    missing = [m for m in months if m not in have]
    info: dict[str, Any] = {"period": f"{months[0]} to {months[-1]}" if len(months) > 1 else months[0]}
    if partial:
        info["partly_covered_months"] = partial
    if missing:
        info["months_with_no_data"] = missing
    return info


# ---------------------------------------------------------------- tools


def data_overview(ctx: Context, _: dict) -> dict:
    df = ctx.df
    full = metrics.complete_months(ctx.monthly)
    return {
        "basis": "actual",
        "first_date": df["posting_date"].min().date().isoformat(),
        "last_date": df["posting_date"].max().date().isoformat(),
        "transactions": int(len(df)),
        "complete_months": [m["month"] for m in full],
        "partly_covered_months": [m["month"] for m in ctx.monthly if m["partial"]],
        "note": "Only months fully covered by statements give fair monthly comparisons.",
    }


def monthly_totals(ctx: Context, args: dict) -> dict:
    rows = ctx.monthly
    if args.get("from_month") or args.get("to_month"):
        start = args.get("from_month") or rows[0]["month"]
        end = args.get("to_month") or rows[-1]["month"]
        months = set(parse_period(f"{start}:{end}", ctx))
        rows = [r for r in rows if r["month"] in months]
    rows = rows[-24:]
    keep = ("month", "partial", "income", "spending", "estimated_surplus", "invested", "moved_to_own_accounts", "fees")
    return {
        "basis": "actual and calculated",
        "meaning": "income excludes refunds and own-account moves; spending is after refunds; "
        "estimated_surplus = income - spending (not the same as money deliberately saved).",
        "months": [money({k: r[k] for k in keep}) for r in rows],
    }


def spending_breakdown(ctx: Context, args: dict) -> dict:
    months = parse_period(args.get("period"), ctx)
    part = ctx.df[ctx.df["month"].isin(months)]
    spend = part[part["group"].isin(SPENDING_GROUPS)]
    gross = -int(spend["amount_cents"].sum())
    refunds = int(part.loc[part["category"] == "refund", "amount_cents"].sum())
    by_cat = (-spend.groupby("category")["amount_cents"].sum()).sort_values(ascending=False)
    by_group = (-spend.groupby("group")["amount_cents"].sum()).sort_values(ascending=False)
    out = spending_rows(part)
    merch = (-out.groupby(out["merchant"].map(ctx.aliases.payee))["amount_cents"].sum()).sort_values(ascending=False)
    n = len(months)
    return {
        "basis": "actual",
        **_period_info(months, ctx),
        "total_spent": rand(gross - refunds),
        "refunds_received": rand(refunds),
        "monthly_average": rand((gross - refunds) / n),
        "by_group": [
            {"group": GROUPS[g], "total": rand(v), "share_pct": round(100 * v / gross, 1) if gross else None}
            for g, v in by_group.items()
            if v > 0
        ],
        "by_category": [
            {
                "category": k,
                "label": CATEGORIES[k].label,
                "total": rand(v),
                "monthly_average": rand(v / n),
                "share_pct": round(100 * v / gross, 1) if gross else None,
            }
            for k, v in by_cat.items()
            if v > 0
        ][:20],
        "top_payees": [{"payee": k, "total": rand(v)} for k, v in merch.head(12).items() if v > 0],
    }


def income_breakdown(ctx: Context, args: dict) -> dict:
    months = parse_period(args.get("period"), ctx)
    inc = income_rows(ctx.df[ctx.df["month"].isin(months)])
    total = int(inc["amount_cents"].sum())
    by_cat = inc.groupby("category")["amount_cents"].sum().sort_values(ascending=False)
    payers = inc.groupby(inc["merchant"].map(ctx.aliases.payee))["amount_cents"].agg(["sum", "count"])
    payers = payers.sort_values("sum", ascending=False).head(10)
    return {
        "basis": "actual",
        **_period_info(months, ctx),
        "total_received": rand(total),
        "monthly_average": rand(total / len(months)),
        "by_category": [
            {"category": k, "label": CATEGORIES[k].label, "total": rand(v), "share_pct": round(100 * v / total, 1)}
            for k, v in by_cat.items()
            if total
        ],
        "top_payers": [
            {"payer": k, "total": rand(r["sum"]), "payments": int(r["count"])} for k, r in payers.iterrows()
        ],
    }


def compare_periods(ctx: Context, args: dict) -> dict:
    if not args.get("period_a") or not args.get("period_b"):
        raise ToolError("Give both period_a (earlier) and period_b (later).")
    a, b = parse_period(args["period_a"], ctx), parse_period(args["period_b"], ctx)
    try:
        result = timeline.compare_periods(ctx.df, a, b, args.get("scope") or None)
    except timeline.ScopeError as exc:
        raise ToolError(str(exc)) from exc
    for row in result.get("top_merchant_changes", []):
        row["merchant"] = ctx.aliases.payee(row["merchant"])
    return {
        "basis": "actual (monthly averages, so periods of different length compare fairly)",
        **money(result),
    }


def find_transactions(ctx: Context, args: dict) -> dict:
    df = ctx.df
    if args.get("period"):
        df = df[df["month"].isin(parse_period(args["period"], ctx))]
    category = _category(args.get("category"))
    if category:
        df = df[df["category"] == category]
    direction = args.get("direction") or "any"
    if direction == "out":
        df = df[df["amount_cents"] < 0]
    elif direction == "in":
        df = df[df["amount_cents"] > 0]
    payees = df["merchant"].map(ctx.aliases.payee)
    text = (args.get("payee") or "").strip()
    if text:
        if len(text) < 2:
            raise ToolError("Search text must be at least 2 characters.")
        df = df[payees.str.contains(re.escape(text), case=False, regex=True)]
        payees = payees[df.index]
    limit = _int(args.get("limit"), 1, MAX_ROWS, 10)
    newest = df.sort_values("posting_date", ascending=False)
    rows = [
        {
            "date": r["posting_date"].date().isoformat(),
            "payee": payees[i],
            "amount": rand(r["amount_cents"]),
            "category": r["label"],
        }
        for i, r in newest.head(limit).iterrows()
    ]
    spent, received = (
        -int(df.loc[df["amount_cents"] < 0, "amount_cents"].sum()),
        int(df.loc[df["amount_cents"] > 0, "amount_cents"].sum()),
    )
    return {
        "basis": "actual",
        "matching_transactions": int(len(df)),
        "total_out": rand(spent),
        "total_in": rand(received),
        "first_date": df["posting_date"].min().date().isoformat() if len(df) else None,
        "last_date": df["posting_date"].max().date().isoformat() if len(df) else None,
        "newest": rows,
        "note": f"Totals cover all {len(df)} matches; only the newest {len(rows)} are listed.",
    }


def recurring_payments(ctx: Context, _: dict) -> dict:
    result = recurring.detect(ctx.df)
    keep = ("direction", "label", "cadence", "status", "usual_amount", "amount_type", "monthly_cost", "next_expected")
    items = []
    for i in result["items"][:30]:
        row = {k: i[k] for k in keep}
        row["payee"] = ctx.aliases.payee(i["merchant"])
        if i.get("amount_change"):
            row["amount_change"] = i["amount_change"]
        items.append(money(row))
    return {
        "basis": "statistical (regular gaps between payments to the same place)",
        "active_monthly_outgoing": rand(result.get("active_monthly_outgoing", 0)),
        "items": items,
    }


def unusual_payments(ctx: Context, args: dict) -> dict:
    days = _int(args.get("days"), 7, 730, 90)
    since = ctx.df["posting_date"].max() - pd.Timedelta(days=days)
    known = recurring.detect(ctx.df)["items"]
    result = anomalies.detect(ctx.df, ctx.monthly, since, ctx.dismissed, recurring_items=known)
    tx = [
        money(
            {
                "date": t["date"],
                "payee": ctx.aliases.payee(t["merchant"]),
                "category": t["label"],
                "amount": t["amount"],
                "strength": t["strength"],
                "why": t["reasons"],
            }
        )
        for t in result["transactions"][:15]
    ]
    spikes = [
        money({k: s[k] for k in ("month", "label", "amount", "typical", "ratio")}) for s in result["month_spikes"]
    ]
    return {
        "basis": "statistical and machine learning (robust statistics; Isolation Forest when there is enough data)",
        "window_days": days,
        "payments": tx,
        "month_spikes": spikes,
        "note": "Unusual means worth a look, not wrong. Items the person dismissed are left out.",
    }


def forecast_tool(ctx: Context, args: dict) -> dict:
    result = forecast.forecast(ctx.monthly, _int(args.get("horizon"), 1, 6, 3))
    result.pop("explanation", None)
    for part in ("income", "spending"):
        if isinstance(result.get(part), dict):
            result[part].pop("candidate_errors", None)
    return {"basis": "estimate (time series model tested on past months)", **money(result)}


def financial_health(ctx: Context, args: dict) -> dict:
    result = metrics.financial_health(ctx.monthly, ctx.df, _int(args.get("months"), 3, 24, 6))
    result.pop("explanation", None)
    result.pop("disclaimer", None)
    return {"basis": "calculated", **money(result)}


def habits(ctx: Context, args: dict) -> dict:
    result = behaviour.behaviour_signals(ctx.df, ctx.monthly, _int(args.get("months"), 2, 24, 6))
    signals = [
        {
            "title": s["title"],
            "kind": s["kind"],
            "headline": s["headline"],
            "detail": s["explanation"],
            "evidence": money(s.get("evidence", {})),
        }
        for s in result.get("signals", [])
    ]
    return {"basis": "calculated", "months": result.get("months"), "signals": signals}


def category_trend(ctx: Context, args: dict) -> dict:
    category = _category(args.get("category"))
    if not category:
        raise ToolError("Give a category key.")
    months = _int(args.get("months"), 3, 36, 12)
    result = timeline.category_trends(ctx.df, ctx.monthly, months)
    series = result["series"].get(category)
    if series is None:
        return {"basis": "actual", "category": CATEGORIES[category].label, "note": "No spending in this category."}
    return {
        "basis": "actual",
        "category": CATEGORIES[category].label,
        "partly_covered_months": result.get("partial_months", []),
        "by_month": [{"month": m, "spent": rand(v)} for m, v in zip(result["months"], series, strict=True)],
    }


# ---------------------------------------------------------------- definitions sent to Claude

_PERIOD = {"type": "string", "description": "A month like 2026-03, or a range like 2026-01:2026-03."}
_CATEGORY = {"type": "string", "enum": sorted(CATEGORIES), "description": "A category key."}
_SCOPES = sorted({*CATEGORIES, *GROUPS, "food", "transport", "all"})


def _tool(name: str, description: str, properties: dict | None = None, required: list[str] | None = None) -> dict:
    return {
        "name": name,
        "description": description,
        "input_schema": {
            "type": "object",
            "properties": properties or {},
            "required": required or [],
            "additionalProperties": False,
        },
    }


TOOLS: list[dict] = [
    _tool(
        "data_overview",
        "What data exists: first and last date, number of transactions, complete and partly covered months. "
        "Call this first when you need to know which months to ask about.",
    ),
    _tool(
        "monthly_totals",
        "Income, spending, estimated surplus, invested, moved to own accounts and bank fees for each month "
        "(at most 24 months).",
        {"from_month": {"type": "string", "description": "YYYY-MM"}, "to_month": {"type": "string"}},
    ),
    _tool(
        "spending_breakdown",
        "Spending in a period by group, by category and by payee, with totals and monthly averages. "
        "Default: the last three complete months.",
        {"period": _PERIOD},
    ),
    _tool(
        "income_breakdown",
        "Money received in a period by category and by payer. Default: the last three complete months.",
        {"period": _PERIOD},
    ),
    _tool(
        "compare_periods",
        "Compare monthly average spending between an earlier and a later period, overall or for one "
        "category, group, or 'food'/'transport'. Shows which categories and payees changed most.",
        {"period_a": _PERIOD, "period_b": _PERIOD, "scope": {"type": "string", "enum": _SCOPES}},
        ["period_a", "period_b"],
    ),
    _tool(
        "find_transactions",
        "Find transactions by payee name (or alias such as 'Person 2'), category, period and direction. "
        "Returns the count, totals in and out across all matches, and the newest matches.",
        {
            "payee": {"type": "string", "description": "Part of a business name, or an alias like 'Person 2'."},
            "category": _CATEGORY,
            "period": _PERIOD,
            "direction": {"type": "string", "enum": ["in", "out", "any"]},
            "limit": {"type": "integer", "minimum": 1, "maximum": MAX_ROWS},
        },
    ),
    _tool("recurring_payments", "Regular payments and income found in the data, with usual amounts and cadence."),
    _tool(
        "unusual_payments",
        "Payments and months that stand out from the person's normal pattern.",
        {"days": {"type": "integer", "minimum": 7, "maximum": 730, "description": "Look back this many days."}},
    ),
    _tool(
        "forecast",
        "Expected income, spending and surplus for the next months, with a likely range. This is an estimate.",
        {"horizon": {"type": "integer", "minimum": 1, "maximum": 6}},
    ),
    _tool(
        "financial_health",
        "Income-to-spending ratio, estimated savings rate, surplus months, fixed and lifestyle shares of income.",
        {"months": {"type": "integer", "minimum": 3, "maximum": 24}},
    ),
    _tool(
        "habits",
        "Spending habits found in the data: cash use, bank fees, takeaways versus groceries, small purchases, "
        "payday spending, repeating payments and more.",
        {"months": {"type": "integer", "minimum": 2, "maximum": 24}},
    ),
    _tool(
        "category_trend",
        "Month-by-month spending in one category.",
        {"category": _CATEGORY, "months": {"type": "integer", "minimum": 3, "maximum": 36}},
        ["category"],
    ),
]

HANDLERS: dict[str, Callable[[Context, dict], dict]] = {
    "data_overview": data_overview,
    "monthly_totals": monthly_totals,
    "spending_breakdown": spending_breakdown,
    "income_breakdown": income_breakdown,
    "compare_periods": compare_periods,
    "find_transactions": find_transactions,
    "recurring_payments": recurring_payments,
    "unusual_payments": unusual_payments,
    "forecast": forecast_tool,
    "financial_health": financial_health,
    "habits": habits,
    "category_trend": category_trend,
}


def run_tool(ctx: Context, name: str, args: Any) -> tuple[str, bool]:
    """Run one tool. Returns (JSON text, is_error). Never raises for a bad call."""
    handler = HANDLERS.get(name)
    ctx.calls.append(name)
    if handler is None:
        return f"There is no tool called {name!r}.", True
    if not isinstance(args, dict):
        return "Tool input must be an object.", True
    try:
        result = handler(ctx, args)
    except ToolError as exc:
        return str(exc), True
    text = json.dumps(ctx.aliases.hide(result), ensure_ascii=False, default=str)
    ctx.figures.update(RAND_RE.findall(text))
    return text, False
