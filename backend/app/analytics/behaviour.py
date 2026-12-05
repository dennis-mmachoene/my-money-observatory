"""Behaviour signals: patterns in how money is spent, each with its evidence.

These are observations, not judgements. Each signal says what was seen, the
numbers behind it, and why it might matter. Nothing is labelled irresponsible:
the person can confirm, dismiss or correct the transactions behind a signal.

Signal kinds: "positive", "neutral", "watch" (worth a look), "concern" (clear
pattern that costs money or adds risk).
"""

from __future__ import annotations

import re
import statistics
from dataclasses import asdict, dataclass, field

import pandas as pd

from app.analytics.frame import SPENDING_GROUPS
from app.analytics.metrics import complete_months
from app.etl.money import format_rands as R

SMALL_PURCHASE_CENTS = 5000  # R50
FOOD = ("groceries", "takeaways", "restaurants")

FEE_TYPES: list[tuple[str, re.Pattern, bool]] = [
    # (label, pattern on the fee description, avoidable?)
    ("Cash withdrawal fees", re.compile(r"cash withdrawal|atm|cashback|purchase & cash", re.I), True),
    ("Cash send fees", re.compile(r"cash sen[dt]", re.I), True),
    (
        "Insufficient funds, declined and limit fees",
        re.compile(r"insufficient|declin|limit exceeded|stop payment|balance enquiry", re.I),
        True,
    ),
    ("International fees", re.compile(r"international", re.I), True),
    ("SMS notification fees", re.compile(r"sms", re.I), True),
    (
        "Payment fees",
        re.compile(r"immediate payment|payshap|external payment|capitec pay|voucher|prepaid", re.I),
        False,
    ),
    ("Monthly admin fee", re.compile(r"admin fee", re.I), False),
    ("Card replacement fees", re.compile(r"card replacement", re.I), True),
]


@dataclass
class Signal:
    id: str
    title: str
    kind: str
    headline: str
    explanation: str
    evidence: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def _window(df: pd.DataFrame, months: list[str]) -> pd.DataFrame:
    return df[df["month"].isin(months)]


def _out(df: pd.DataFrame) -> pd.DataFrame:
    return df[df["group"].isin(SPENDING_GROUPS) & (df["amount_cents"] < 0)]


def fee_signal(win: pd.DataFrame, n: int) -> Signal | None:
    fees = win[(win["category"] == "bank_fees") & (win["amount_cents"] < 0)]
    if fees.empty:
        return None
    rows = []
    for label, pat, avoidable in FEE_TYPES:
        mask = fees["description"].str.contains(pat)
        total = -int(fees.loc[mask, "amount_cents"].sum())
        if total:
            rows.append({"type": label, "total": total, "count": int(mask.sum()), "avoidable": avoidable})
        fees = fees[~mask]
    if len(fees):
        rows.append(
            {"type": "Other fees", "total": -int(fees["amount_cents"].sum()), "count": len(fees), "avoidable": False}
        )
    total = sum(r["total"] for r in rows)
    avoidable = sum(r["total"] for r in rows if r["avoidable"])
    biggest = max((r for r in rows if r["avoidable"]), key=lambda r: r["total"], default=None)
    per_month = avoidable / n
    kind = "concern" if per_month >= 15000 else "watch" if per_month >= 3000 else "positive"
    return Signal(
        "bank_fees",
        "Bank fees",
        kind,
        f"{R(avoidable)} of your {R(total)} in fees over {n} months could be avoided.",
        f"You paid {R(total)} in bank fees in the last {n} months, about {R(total // n)} a month. "
        + (
            f"The biggest avoidable part was {biggest['type'].lower()} ({R(biggest['total'])}, "
            f"{biggest['count']} times). "
            if biggest
            else ""
        )
        + "Card payments and app transfers to Capitec clients cost less than cash withdrawals and cash sends.",
        {"months": n, "total": total, "avoidable": avoidable, "by_type": rows},
    )


def atm_signal(win: pd.DataFrame, n: int) -> Signal | None:
    cash = win[(win["category"] == "cash") & (win["amount_cents"] < 0)]
    if cash.empty:
        return None
    count = len(cash)
    per_month = round(count / n, 1)
    avg = -int(cash["amount_cents"].mean())
    small = int((cash["amount_cents"] > -20000).sum())
    kind = "concern" if per_month >= 8 else "watch" if per_month >= 4 else "neutral"
    return Signal(
        "cash_withdrawals",
        "Cash withdrawals and cash sends",
        kind,
        f"About {per_month} cash withdrawals or sends a month, on average {R(avg)} each.",
        f"In the last {n} months you took out or sent cash {count} times, {small} of them under R200. "
        "Each one carries a fee of about R10, so many small withdrawals cost more than a few larger ones. "
        "Cash also hides what the money was spent on, which limits this analysis.",
        {
            "months": n,
            "count": count,
            "per_month": per_month,
            "average": avg,
            "under_r200": small,
            "total": -int(cash["amount_cents"].sum()),
        },
    )


def small_purchases_signal(win: pd.DataFrame, n: int) -> Signal | None:
    out = _out(win)
    out = out[out["group"].isin(["discretionary", "unclear"]) & (out["amount_cents"] > -SMALL_PURCHASE_CENTS)]
    if len(out) < 10:
        return None
    total = -int(out["amount_cents"].sum())
    per_month = round(len(out) / n, 1)
    top = (-out.groupby("label")["amount_cents"].sum()).sort_values(ascending=False).head(3)
    kind = "watch" if per_month >= 30 else "neutral"
    return Signal(
        "small_purchases",
        "Frequent small purchases",
        kind,
        f"{per_month} lifestyle purchases under R50 a month, adding up to {R(total // n)} a month.",
        f"Small amounts are easy to overlook. In the last {n} months they came to {R(total)}. "
        f"Most went to {', '.join(k.lower() for k in top.index)}.",
        {
            "months": n,
            "count": len(out),
            "per_month": per_month,
            "total": total,
            "top_categories": {k: int(v) for k, v in top.items()},
        },
    )


def airtime_signal(win: pd.DataFrame, n: int) -> Signal | None:
    air = win[(win["category"] == "cellphone_data") & (win["amount_cents"] < 0)]
    tiny = air[air["amount_cents"] > -3500]
    if len(tiny) < 3 * n:
        return None
    return Signal(
        "small_airtime",
        "Many small airtime and data top-ups",
        "watch",
        f"{round(len(tiny) / n, 1)} top-ups under R35 a month.",
        f"You bought airtime or data in small amounts {len(tiny)} times in {n} months "
        f"({R(-int(tiny['amount_cents'].sum()))}). Small bundles usually cost more per MB or minute than a "
        "monthly bundle of the same total, and app prepaid purchases add a fee each time.",
        {
            "months": n,
            "count": len(tiny),
            "total": -int(tiny["amount_cents"].sum()),
            "all_airtime_total": -int(air["amount_cents"].sum()),
        },
    )


def food_signal(win: pd.DataFrame, prev: pd.DataFrame, n: int) -> Signal | None:
    def mix(d: pd.DataFrame) -> tuple[int, int]:
        f = d[d["category"].isin(FOOD) & (d["amount_cents"] < 0)]
        total = -int(f["amount_cents"].sum())
        eating_out = -int(f.loc[f["category"] != "groceries", "amount_cents"].sum())
        return total, eating_out

    total, out = mix(win)
    if not total:
        return None
    share = round(100 * out / total, 1)
    ptotal, pout = mix(prev)
    pshare = round(100 * pout / ptotal, 1) if ptotal else None
    change = (
        ""
        if pshare is None
        else (
            f" In the {n} months before, it was {pshare}%."
            if abs(share - pshare) >= 3
            else " That is about the same as before."
        )
    )
    kind = "watch" if share >= 50 else "neutral"
    return Signal(
        "food_mix",
        "Takeaways versus groceries",
        kind,
        f"Takeaways and restaurants are {share}% of your food spending.",
        f"You spent {R(total)} on food in the last {n} months: {R(total - out)} on groceries and {R(out)} on "
        f"takeaways, delivery and restaurants.{change}",
        {
            "months": n,
            "food_total": total,
            "eating_out": out,
            "eating_out_share_pct": share,
            "previous_share_pct": pshare,
        },
    )


def _merchant_key(name: str) -> str:
    return re.sub(r"[^a-z]", "", (name or "").lower().split(" ")[0].split("*")[0])[:12]


def subscriptions_signal(df: pd.DataFrame, months: list[str]) -> Signal | None:
    last3 = months[-3:]
    subs = df[
        df["month"].isin(last3)
        & (df["amount_cents"] < 0)
        & (
            df["category"].isin(["subscriptions", "sport_fitness", "internet_phone", "medical_aid"])
            | df["tx_type"].isin(["recurring_card", "debit_order"])
        )
    ]
    if subs.empty:
        return None
    # Capitec marks Bolt, Uber and food delivery as "recurring card" purchases; they are not subscriptions.
    subs = subs[~subs["category"].isin(["ride_hailing", "takeaways", "groceries", "public_transport"])]
    if subs.empty:
        return None
    subs = subs.assign(key=subs["merchant"].map(_merchant_key))
    rows = []
    for key, g in subs.groupby("key"):
        if g["month"].nunique() < 2 or not key:
            continue
        monthly = -int(g["amount_cents"].sum() / len(last3))
        rows.append(
            {
                "name": g["merchant"].iloc[-1],
                "category": g["label"].iloc[-1],
                "months_seen": int(g["month"].nunique()),
                "monthly_cost": monthly,
            }
        )
    if not rows:
        return None
    rows.sort(key=lambda r: r["monthly_cost"], reverse=True)
    total = sum(r["monthly_cost"] for r in rows)
    return Signal(
        "subscriptions",
        "Repeating payments",
        "neutral",
        f"{len(rows)} payments repeat every month, about {R(total)} a month together.",
        "These came out in at least two of the last three months: "
        + "; ".join(f"{r['name']} ({R(r['monthly_cost'])}/month)" for r in rows[:6])
        + ". Check each one is still worth it. Full recurring-payment detection arrives in Phase 3.",
        {"months": last3, "monthly_total": total, "items": rows},
    )


def payday_signal(df: pd.DataFrame, months: list[str]) -> Signal | None:
    shares = []
    for m in months:
        g = df[df["month"] == m]
        pay = g[g["category"] == "salary"]
        if pay.empty:
            pay = g[(g["group"] == "income") & (g["amount_cents"] > 0)]
        if pay.empty:
            continue
        payday = pay.loc[pay["amount_cents"].idxmax(), "posting_date"]
        flex = g[g["group"].isin(["discretionary", "unclear"]) & (g["amount_cents"] < 0)]
        total = -int(flex["amount_cents"].sum())
        if total <= 0:
            continue
        after = flex[(flex["posting_date"] >= payday) & (flex["posting_date"] <= payday + pd.Timedelta(days=3))]
        shares.append(100 * -int(after["amount_cents"].sum()) / total)
    if len(shares) < 3:
        return None
    avg = round(statistics.mean(shares), 1)
    kind = "watch" if avg >= 30 else "neutral"
    return Signal(
        "payday_spending",
        "Spending right after payday",
        kind,
        f"On average {avg}% of your lifestyle and cash spending happens within 3 days of being paid.",
        "Four days are about 13% of a month, so a much higher share means a lot is spent as soon as money "
        "arrives. That can leave little for the rest of the month."
        if avg >= 25
        else "Your spending is spread fairly evenly after payday.",
        {"months": months, "average_share_pct": avg, "monthly_shares_pct": [round(s, 1) for s in shares]},
    )


def lifestyle_signal(monthly: list[dict], n: int) -> Signal | None:
    full = complete_months(monthly)
    if len(full) < 2 * n:
        return None
    prev, cur = full[-2 * n : -n], full[-n:]

    def avg(rows: list[dict], key: str) -> float:
        return statistics.mean(r[key] for r in rows)

    def disc(rows: list[dict]) -> float:
        return statistics.mean(r["spending_by_group"]["discretionary"] for r in rows)

    def growth(now: float, before: float) -> float | None:
        return (now - before) / before * 100 if before else None

    inc_g = growth(avg(cur, "income"), avg(prev, "income"))
    sp_g = growth(avg(cur, "spending"), avg(prev, "spending"))
    d_g = growth(disc(cur), disc(prev))
    if inc_g is None or sp_g is None:
        return None
    gap = sp_g - inc_g
    kind = "concern" if gap > 15 else "watch" if gap > 5 or (d_g or 0) > inc_g + 15 else "positive"
    return Signal(
        "lifestyle_inflation",
        "Spending growth compared with income growth",
        kind,
        f"Income changed by {inc_g:+.0f}% and spending by {sp_g:+.0f}% (last {n} months compared with the {n} before).",
        (
            "Spending is growing faster than income. When that continues, the surplus shrinks even as you earn more."
            if gap > 5
            else "Spending is not growing faster than income, so higher income is not all being absorbed by spending."
        )
        + (f" Lifestyle (discretionary) spending changed by {d_g:+.0f}%." if d_g is not None else "")
        + (
            " Your income rose sharply, so some growth in spending is expected; the question is whether the "
            "extra spending is a deliberate choice."
            if inc_g > 30
            else ""
        ),
        {
            "income_growth_pct": round(inc_g, 1),
            "spending_growth_pct": round(sp_g, 1),
            "discretionary_growth_pct": round(d_g, 1) if d_g is not None else None,
            "current_months": [r["month"] for r in cur],
            "previous_months": [r["month"] for r in prev],
        },
    )


def betting_signal(win: pd.DataFrame, n: int) -> Signal | None:
    bets = win[win["category"] == "betting"]
    wins = win[win["category"] == "betting_winnings"]
    staked = -int(bets["amount_cents"].sum())
    if staked <= 0:
        return None
    won = int(wins["amount_cents"].sum())
    return Signal(
        "betting",
        "Betting and lottery",
        "watch" if staked - won > 50000 * n / 6 else "neutral",
        f"{R(staked)} spent on betting in {n} months, {R(won)} paid back.",
        f"You placed {len(bets)} bets or betting voucher purchases in the last {n} months. "
        f"The net result was {R(won - staked)}. Betting vouchers also carry a fee each time.",
        {"months": n, "staked": staked, "won": won, "net": won - staked, "count": int(len(bets))},
    )


def shortfall_signal(win: pd.DataFrame, n: int) -> Signal | None:
    events = win[
        (win["category"] == "bank_fees")
        & win["description"].str.contains("insufficient|declin", case=False, regex=True)
    ]
    low_days = win.groupby("posting_date")["balance_cents"].min()
    low = int((low_days < 5000).sum())
    if events.empty and low == 0:
        return Signal(
            "shortfalls",
            "Running low",
            "positive",
            "No declined or insufficient-funds events in this period.",
            "Your account did not run dry in a way that caused declined payments.",
            {"months": n},
        )
    return Signal(
        "shortfalls",
        "Running low before month end",
        "watch" if len(events) or low > 5 else "neutral",
        f"{len(events)} declined or insufficient-funds events and {low} days with under R50 left.",
        "Running out before the next payment can lead to declined debit orders, penalty fees and borrowing. "
        "Look at which days it happens: it is often the week before payday.",
        {"months": n, "events": int(len(events)), "days_under_r50": low},
    )


def unclear_signal(win: pd.DataFrame, n: int) -> Signal | None:
    out = _out(win)
    total = -int(out["amount_cents"].sum())
    unclear = -int(out.loc[out["group"] == "unclear", "amount_cents"].sum())
    if not total:
        return None
    share = round(100 * unclear / total, 1)
    if share < 15:
        return None
    return Signal(
        "unclear_spending",
        "Spending we cannot see into",
        "watch",
        f"{share}% of your spending is cash or payments to people.",
        "For these payments the bank statement does not say what they were for, so the analysis can only "
        "go so far. Labelling regular ones (for example rent or support for family) makes every other insight sharper.",
        {"months": n, "share_pct": share, "total": unclear},
    )


def savings_habit_signal(win: pd.DataFrame, n: int) -> Signal | None:
    rounds = win[win["tx_type"] == "savings_transfer"]
    out = -int(rounds.loc[rounds["amount_cents"] < 0, "amount_cents"].sum())
    back = int(rounds.loc[rounds["amount_cents"] > 0, "amount_cents"].sum())
    if out == 0:
        return None
    kept = out - back
    return Signal(
        "round_up_savings",
        "Round-up savings",
        "positive" if kept > 0 else "neutral",
        f"Round-ups moved {R(out)} to savings; {R(back)} came back.",
        "Automatic round-ups are a good habit. "
        + (
            "Most of it stayed saved."
            if kept > out / 2
            else "Most of it was moved back to your main account, so it worked more like a buffer than savings."
        ),
        {"months": n, "moved_out": out, "moved_back": back, "kept": kept},
    )


def behaviour_signals(df: pd.DataFrame, monthly: list[dict], months: int = 6) -> dict:
    full = complete_months(monthly)
    if len(full) < 2:
        return {"available": False, "signals": [], "explanation": "At least two complete months are needed."}
    cur = [m["month"] for m in full[-months:]]
    prev = [m["month"] for m in full[-2 * months : -months]]
    n = len(cur)
    win, before = _window(df, cur), _window(df, prev)
    candidates = [
        fee_signal(win, n),
        atm_signal(win, n),
        small_purchases_signal(win, n),
        airtime_signal(win, n),
        food_signal(win, before, n),
        subscriptions_signal(df, cur),
        payday_signal(df, cur),
        lifestyle_signal(monthly, months),
        betting_signal(win, n),
        shortfall_signal(win, n),
        unclear_signal(win, n),
        savings_habit_signal(win, n),
    ]
    order = {"concern": 0, "watch": 1, "neutral": 2, "positive": 3}
    signals = sorted((s for s in candidates if s), key=lambda s: order[s.kind])
    return {
        "available": True,
        "months": cur,
        "signals": [s.to_dict() for s in signals],
        "explanation": "Patterns found in your last "
        f"{n} complete months. Each one shows the evidence; open it to see the transactions behind it.",
    }
