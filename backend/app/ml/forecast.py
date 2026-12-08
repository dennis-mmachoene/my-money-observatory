"""Forecasts of monthly income, spending and estimated surplus, with honest ranges.

Method:
1. Only complete months are used, at most the last 36, so old habits do not
   dominate. At least 12 complete months are required.
2. Several candidate methods are tested:
   - last month repeated (naive baseline)
   - average of the last six months
   - exponential smoothing with a damped trend (statsmodels)
   - the same with a yearly pattern, only with 36 or more months
   - the same month last year (only with 24 or more months)
3. Each candidate is backtested: for each of the last 12 months (or fewer if
   history is short) it forecasts from the data before that month, and its
   errors are recorded. The candidate with the smallest average error wins.
   If the fancier models do not beat the simple ones, a simple one is used and
   the result says so.
4. The range around each forecast comes from the winner's real backtest errors
   (10th to 90th percentile), so an 80% range reflects how wrong it has
   actually been, not a textbook assumption.

The surplus forecast is income forecast minus spending forecast. Its range
comes from backtesting that difference against the surplus that really happened.
"""

from __future__ import annotations

import logging
import warnings
from collections.abc import Callable

import numpy as np
import pandas as pd

from app.analytics.metrics import consecutive_complete_months
from app.ml.common import MIN, rands, unavailable

log = logging.getLogger(__name__)

MAX_HISTORY = 36
BACKTEST_ORIGINS = 12
MIN_BACKTEST_ERRORS = 6
METHOD = "Time series: candidates compared by backtest; range from real backtest errors"

Forecaster = Callable[[np.ndarray, int], np.ndarray]


def naive(y: np.ndarray, h: int) -> np.ndarray:
    return np.repeat(y[-1], h)


def mean6(y: np.ndarray, h: int) -> np.ndarray:
    return np.repeat(y[-6:].mean(), h)


def seasonal_naive(y: np.ndarray, h: int) -> np.ndarray:
    return np.array([y[-12 + (i % 12)] for i in range(h)])


def _ets(y: np.ndarray, h: int, seasonal: bool) -> np.ndarray:
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # convergence chatter on short series; quality is judged by backtest
        model = ExponentialSmoothing(
            y.astype(float),
            trend="add",
            damped_trend=True,
            seasonal="add" if seasonal else None,
            seasonal_periods=12 if seasonal else None,
            initialization_method="estimated",
        ).fit()
        return np.asarray(model.forecast(h))


def ets(y: np.ndarray, h: int) -> np.ndarray:
    return _ets(y, h, seasonal=False)


def ets_seasonal(y: np.ndarray, h: int) -> np.ndarray:
    return _ets(y, h, seasonal=True)


CANDIDATES: dict[str, tuple[str, Forecaster, int]] = {
    # key: (plain name, function, minimum history needed to fit)
    "naive": ("last month repeated", naive, 1),
    "mean6": ("average of the last six months", mean6, 6),
    "ets": ("exponential smoothing with a damped trend", ets, 10),
    "seasonal_naive": ("same month last year", seasonal_naive, 24),
    "ets_seasonal": ("exponential smoothing with a yearly pattern", ets_seasonal, MIN.seasonal_months),
}
SIMPLE = {"naive", "mean6", "seasonal_naive"}


def backtest(y: np.ndarray, h: int, candidates: list[str]) -> dict[str, np.ndarray]:
    """Rolling origin. Returns, per candidate, an array of shape (origins, h) of forecasts; NaN where unavailable."""
    n = len(y)
    origins = list(range(max(6, n - BACKTEST_ORIGINS), n))
    out = {c: np.full((len(origins), h), np.nan) for c in candidates}
    for row, origin in enumerate(origins):
        history = y[:origin]
        for c in candidates:
            _, fn, need = CANDIDATES[c]
            if len(history) < need:
                continue
            try:
                out[c][row] = fn(history, h)
            except Exception:  # noqa: BLE001 - a failed fit just means this candidate has no forecast here
                log.debug("candidate %s failed at origin %d", c, origin, exc_info=True)
    out["_origins"] = np.array(origins)
    return out


def _errors(pred: np.ndarray, y: np.ndarray, origins: np.ndarray) -> np.ndarray:
    """Forecast minus actual, per origin and step; NaN where the actual is beyond the data."""
    errs = np.full(pred.shape, np.nan)
    for row, origin in enumerate(origins):
        for step in range(pred.shape[1]):
            t = origin + step
            if t < len(y):
                errs[row, step] = pred[row, step] - y[t]
    return errs


def _interval(point: np.ndarray, errs: np.ndarray) -> tuple[np.ndarray, np.ndarray, bool]:
    """80% range from backtest errors at each step ahead. Widens by step if errors are few."""
    lo, hi = np.empty_like(point), np.empty_like(point)
    reliable = True
    for step in range(len(point)):
        e = errs[:, step]
        e = e[~np.isnan(e)]
        if len(e) < MIN_BACKTEST_ERRORS:
            e = errs[~np.isnan(errs)]  # pool all steps
            reliable = False
        lo[step] = point[step] - np.quantile(e, 0.9)
        hi[step] = point[step] - np.quantile(e, 0.1)
    return lo, hi, reliable


def forecast_series(y: np.ndarray, h: int) -> dict:
    n = len(y)
    # A candidate joins only if it can be tested on enough past months.
    candidates = [c for c, (_, _, need) in CANDIDATES.items() if n >= max(need, 6) + MIN_BACKTEST_ERRORS]
    bt = backtest(y, h, candidates)
    origins = bt.pop("_origins")
    errors = {c: _errors(bt[c], y, origins) for c in candidates}
    # Compare every candidate on the same months, so none is judged on easier ones.
    common = np.all([~np.isnan(bt[c][:, 0]) for c in candidates], axis=0)
    scores = {c: float(np.nanmean(np.abs(errors[c][common]))) for c in candidates}
    best = min(scores, key=scores.get)
    baseline = min((c for c in scores if c in SIMPLE), key=scores.get)
    point = CANDIDATES[best][1](y, h)
    lo, hi, reliable = _interval(point, errors[best])
    return {
        "best": best,
        "baseline": baseline,
        "scores": {c: round(s) for c, s in scores.items()},
        "point": point,
        "low": lo,
        "high": hi,
        "reliable": reliable,
        "backtest_preds": bt[best],
        "origins": origins,
    }


def _months_after(last: str, h: int) -> list[str]:
    start = pd.Period(last, "M")
    return [str(start + i) for i in range(1, h + 1)]


def forecast(monthly: list[dict], horizon: int = 3) -> dict:
    window = consecutive_complete_months(monthly)[-MAX_HISTORY:]
    if len(window) < MIN.forecast_months:
        return unavailable(
            METHOD,
            f"You have {len(window)} complete months of statements in a row "
            "(a gap between statements starts the count again).",
            f"Forecasts need at least {MIN.forecast_months}, so they can be tested on months that already happened.",
        )
    months = [m["month"] for m in window]
    future = _months_after(months[-1], horizon)
    series = {
        "income": np.array([m["income"] for m in window], dtype=float),
        "spending": np.array([m["spending"] for m in window], dtype=float),
    }
    results = {k: forecast_series(v, horizon) for k, v in series.items()}
    out: dict = {
        "available": True,
        "method": METHOD,
        "history_months": len(window),
        "history_from": months[0],
        "history_to": months[-1],
        "months": future,
    }
    for key, r in results.items():
        out[key] = _present(key, r, future, series[key])
    out["estimated_surplus"] = _surplus(results, series, future)
    out["explanation"] = _explain(out)
    return out


def _present(key: str, r: dict, future: list[str], y: np.ndarray) -> dict:
    best_name = CANDIDATES[r["best"]][0]
    gain = None
    if r["best"] not in SIMPLE and r["scores"][r["baseline"]]:
        gain = round(100 * (1 - r["scores"][r["best"]] / r["scores"][r["baseline"]]))
    typical_error = r["scores"][r["best"]]
    mean = float(np.mean(y[-12:])) or 1.0
    return {
        "method": r["best"],
        "method_name": best_name,
        "beats_simple_baseline_by_pct": gain,
        "average_backtest_error": typical_error,
        "error_as_pct_of_typical_month": round(100 * typical_error / abs(mean)),
        "range_reliable": r["reliable"],
        "candidate_errors": r["scores"],
        "forecast": [
            {"month": m, "expected": int(round(p)), "low": int(round(lo)), "high": int(round(hi))}
            for m, p, lo, hi in zip(future, r["point"], r["low"], r["high"], strict=True)
        ],
    }


def _surplus(results: dict, series: dict, future: list[str]) -> dict:
    inc, sp = results["income"], results["spending"]
    surplus_actual = series["income"] - series["spending"]
    point = inc["point"] - sp["point"]
    # Backtest the difference of the two chosen methods against real surplus.
    pred = inc["backtest_preds"] - sp["backtest_preds"]
    errs = _errors(pred, surplus_actual, inc["origins"])
    lo, hi, reliable = _interval(point, errs)
    return {
        "method_name": "income forecast minus spending forecast",
        "range_reliable": reliable,
        "forecast": [
            {"month": m, "expected": int(round(p)), "low": int(round(a)), "high": int(round(b))}
            for m, p, a, b in zip(future, point, lo, hi, strict=True)
        ],
    }


def _explain(out: dict) -> str:
    first = out["months"][0]
    parts = []
    for key, word in (("income", "Income"), ("spending", "Spending")):
        f = out[key]["forecast"][0]
        parts.append(
            f"{word} for {first} is expected around {rands(f['expected'])} "
            f"(likely between {rands(f['low'])} and {rands(f['high'])}), using {out[key]['method_name']}."
        )
        if out[key]["beats_simple_baseline_by_pct"] is not None:
            parts.append(
                f"In testing it was {out[key]['beats_simple_baseline_by_pct']}% more accurate "
                "than the best simple method."
            )
        else:
            parts.append("The more advanced models did not beat this simple method in testing, so it is used.")
    s = out["estimated_surplus"]["forecast"][0]
    parts.append(
        f"That leaves an estimated surplus of {rands(s['expected'])} "
        f"(between {rands(s['low'])} and {rands(s['high'])}). The range is where about 8 in 10 outcomes "
        "fell when this was tested on past months. It is an estimate, not a promise."
    )
    if not all(out[k]["range_reliable"] for k in ("income", "spending")):
        parts.append("There were few past months to test on, so treat the ranges as rough.")
    return " ".join(parts)
