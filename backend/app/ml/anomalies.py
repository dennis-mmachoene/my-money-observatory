"""Unusual transactions and unusual months.

Three detectors, each named in its results so statistics and ML are never confused:

1. Robust statistics (per category). A payment is flagged when it is far above
   what you usually spend in that category, measured with the median and the
   median absolute deviation (MAD) of the log of the amount. These ignore a few
   extreme values, unlike the average and standard deviation. Score: modified
   z-score (Iglewicz and Hoaglin), flagged at 3.5 or more.
2. Isolation Forest (machine learning). It looks at several things at once:
   amount, time of day, day of the week and month, and how familiar the merchant,
   category and payment type are. It finds payments that are easy to separate
   from the rest. It only runs with at least 200 payments out, and its reasons
   are worked out afterwards by checking which features were extreme.
3. Month spikes (statistics). A category's spending in a month compared with the
   median of the six complete months before it.

Payments under R200 are never flagged: small surprises are not worth your time.
Anything you dismiss stays dismissed.
"""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from app.analytics.frame import SPENDING_GROUPS
from app.ml.common import MIN, rands
from app.ml.recurring import merchant_key

log = logging.getLogger(__name__)

MIN_FLAG_CENTS = 20_000  # R200
ROBUST_Z = 3.5
IF_CONTAMINATION = 0.01
SPIKE_RATIO = 1.5
SPIKE_MIN_CENTS = 50_000  # R500
SPIKE_HISTORY = 6
SEED = 42


def outflows(df: pd.DataFrame) -> pd.DataFrame:
    out = df[df["group"].isin(SPENDING_GROUPS) & (df["amount_cents"] < 0) & (df["category"] != "bank_fees")].copy()
    out["spend"] = -out["amount_cents"]
    return out


def robust_flags(out: pd.DataFrame) -> pd.DataFrame:
    """Modified z-score per category, on the log of the amount.

    Spending varies by multiples (R40 and R400 taxis are both normal), so distance
    is measured on a log scale. Returns flagged rows with score and typical amount.
    """
    rows = []
    for _category, g in out.groupby("category"):
        if len(g) < MIN.robust_z_rows:
            continue
        x = np.log1p(g["spend"].astype(float) / 100)
        med = float(x.median())
        mad = float((x - med).abs().median())
        # Most payments identical (a fixed debit order) gives MAD 0; then a 10% jump counts as one unit.
        mad = max(mad, 0.1)
        z = 0.6745 * (x - med) / mad
        hit = g[(z >= ROBUST_Z) & (g["spend"] >= MIN_FLAG_CENTS)].copy()
        hit["score"] = z[hit.index].round(1)
        hit["typical"] = int(g["spend"].median())
        rows.append(hit)
    return pd.concat(rows) if rows else out.iloc[0:0].assign(score=[], typical=[])


def _features(out: pd.DataFrame) -> pd.DataFrame:
    def familiarity(col: str) -> pd.Series:
        return np.log1p(out[col].map(out[col].value_counts()))

    ts = pd.to_datetime(out["transaction_at"], errors="coerce")
    has_time = ts.notna().mean() > 0.5
    feats = pd.DataFrame(
        {
            "log_amount": np.log1p(out["spend"] / 100),
            "weekday": out["posting_date"].dt.day_of_week,
            "day_of_month": out["posting_date"].dt.day,
            "merchant_familiarity": familiarity("merchant"),
            "category_familiarity": familiarity("category"),
            "type_familiarity": familiarity("tx_type"),
        },
        index=out.index,
    )
    if has_time:
        feats["hour"] = (ts.dt.hour + ts.dt.minute / 60).fillna((ts.dt.hour + ts.dt.minute / 60).median())
    return feats


def _reasons(row: pd.Series, feats: pd.DataFrame) -> list[str]:
    """Explain an Isolation Forest flag by finding which features were at the extremes."""
    reasons = []
    pct = (feats < row).mean()  # share of payments below this one, per feature
    if pct["log_amount"] >= 0.97:
        reasons.append("one of your largest payments")
    if pct["merchant_familiarity"] <= 0.05:
        reasons.append("a merchant you rarely or never pay")
    if pct["category_familiarity"] <= 0.05:
        reasons.append("a rare kind of spending for you")
    if pct["type_familiarity"] <= 0.05:
        reasons.append("an unusual payment method for you")
    if "hour" in feats and (row["hour"] < 5 or (feats["hour"] < row["hour"]).mean() >= 0.99):
        reasons.append(f"made at an unusual time ({int(row['hour']):02d}:{int(row['hour'] % 1 * 60):02d})")
    return reasons or ["an unusual mix of amount, timing and merchant"]


def isolation_flags(out: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    if len(out) < MIN.isolation_forest_rows:
        return out.iloc[0:0], {
            "used": False,
            "reason": f"Needs at least {MIN.isolation_forest_rows} payments out; you have {len(out)}.",
        }
    feats = _features(out)
    model = IsolationForest(n_estimators=200, contamination=IF_CONTAMINATION, random_state=SEED)
    labels = model.fit_predict(feats)
    scores = -model.score_samples(feats)  # higher means more unusual
    hit = out[(labels == -1) & (out["spend"] >= MIN_FLAG_CENTS)].copy()
    hit["score"] = np.round(scores[out.index.get_indexer(hit.index)], 3)
    hit["reasons"] = [_reasons(feats.loc[i], feats) for i in hit.index]
    info = {"used": True, "payments_analysed": int(len(out)), "features": list(feats.columns)}
    return hit, info


def month_spikes(df: pd.DataFrame, monthly: list[dict]) -> list[dict]:
    complete = [m["month"] for m in monthly if not m["partial"]]
    if len(complete) < SPIKE_HISTORY + 1:
        return []
    out = outflows(df)
    table = out.pivot_table(index="month", columns="category", values="spend", aggfunc="sum", fill_value=0)
    table = table.reindex(complete, fill_value=0)
    spikes = []
    for month in complete[-3:]:
        pos = complete.index(month)
        history = table.iloc[max(0, pos - SPIKE_HISTORY) : pos]
        if len(history) < SPIKE_HISTORY:
            continue
        for category in table.columns:
            value = int(table.at[month, category])
            past = history[category]
            if (past > 0).sum() < 3:
                continue  # not a regular category, so "usual" is not meaningful
            med = float(past.median())
            if value >= SPIKE_RATIO * med and value - med >= SPIKE_MIN_CENTS:
                label = df.loc[df["category"] == category, "label"].iloc[0]
                spikes.append(
                    {
                        "key": f"spike:{category}:{month}",
                        "kind": "month_spike",
                        "method": "Statistics: month total against the median of the previous six months",
                        "month": month,
                        "category": category,
                        "label": label,
                        "amount": value,
                        "typical": int(med),
                        "ratio": round(value / med, 1) if med else None,
                        "explanation": f"{label} came to {rands(value)} in {month}, against a usual "
                        f"{rands(med)} a month over the six months before.",
                    }
                )
    return spikes


def _expected(r: pd.Series, fixed: list[dict]) -> bool:
    """True when the payment matches a known fixed recurring payment (a debit order seen before)."""
    key = merchant_key(r["merchant"], r["description"])
    return any(
        f["merchant"].lower() == key and abs(r["spend"] - f["usual_amount"]) <= 0.05 * f["usual_amount"] for f in fixed
    )


def detect(
    df: pd.DataFrame,
    monthly: list[dict],
    since: pd.Timestamp | None,
    dismissed: set[str],
    recurring_items: list[dict] | None = None,
) -> dict:
    """Run all detectors. Transactions are reported if posted on or after `since`.

    Payments matching a known fixed recurring payment are not flagged: an expected
    debit order is not a surprise, however rare its category is.
    """
    fixed = [i for i in (recurring_items or []) if i["direction"] == "out" and i["amount_type"] == "fixed"]
    out = outflows(df)
    if fixed and len(out):
        out = out[~out.apply(_expected, axis=1, fixed=fixed)]
    robust = robust_flags(out)
    iso, iso_info = isolation_flags(out)
    items: dict[str, dict] = {}
    for _, r in robust.iterrows():
        key = f"tx:{r['id']}"
        items[key] = _tx_item(key, r)
        items[key]["detectors"].append("robust_statistics")
        items[key]["reasons"].append(
            f"about {r['spend'] / max(r['typical'], 1):.1f} times your usual {r['label']} payment "
            f"of {rands(r['typical'])}"
        )
        items[key]["robust_z"] = float(r["score"])
    for _, r in iso.iterrows():
        key = f"tx:{r['id']}"
        item = items.setdefault(key, _tx_item(key, r))
        item["detectors"].append("isolation_forest")
        item["reasons"].extend(x for x in r["reasons"] if x not in item["reasons"])
        item["isolation_score"] = float(r["score"])
    tx_items = [
        i for i in items.values() if (since is None or pd.Timestamp(i["date"]) >= since) and i["key"] not in dismissed
    ]
    for i in tx_items:
        both = len(i["detectors"]) == 2
        i["strength"] = "strong" if both else "moderate"
        i["explanation"] = f"{rands(i['amount'])} at {i['merchant']} on {i['date']}: " + "; ".join(i["reasons"]) + "."
    tx_items.sort(key=lambda i: i["date"], reverse=True)
    tx_items.sort(key=lambda i: i["strength"] != "strong")  # stable: strong first, newest first within each
    spikes = [s for s in month_spikes(df, monthly) if s["key"] not in dismissed]
    return {"transactions": tx_items, "month_spikes": spikes, "isolation_forest": iso_info}


def _tx_item(key: str, r: pd.Series) -> dict:
    return {
        "key": key,
        "kind": "transaction",
        "transaction_id": r["id"],
        "date": r["posting_date"].date().isoformat(),
        "merchant": r["merchant"],
        "description": r["description"],
        "category": r["category"],
        "label": r["label"],
        "amount": int(r["spend"]),
        "detectors": [],
        "reasons": [],
    }
