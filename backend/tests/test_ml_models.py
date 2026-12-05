"""Forecasts, month types and trends."""

import numpy as np

from app.analytics.metrics import monthly_summary
from app.ml import clusters, forecast, trends
from tests.ml_helpers import history


def _month(month, income, spending, groups=None):
    by = groups or {"essential": spending, "obligation": 0, "discretionary": 0, "unclear": 0, "fees": 0}
    return {
        "month": month,
        "partial": False,
        "income": income,
        "spending": spending,
        "spending_by_group": by,
        "estimated_surplus": income - spending,
    }


def _series(values_income, values_spending):
    out = []
    for i, (inc, sp) in enumerate(zip(values_income, values_spending, strict=True)):
        y, m = divmod(i, 12)
        out.append(_month(f"{2022 + y}-{m + 1:02d}", int(inc), int(sp)))
    return out


def test_forecast_refuses_short_history():
    r = forecast.forecast(monthly_summary(history(n=8)))
    assert not r["available"] and "12" in r["explanation"]


def test_forecast_shape_and_ranges():
    r = forecast.forecast(monthly_summary(history(n=24)), horizon=3)
    assert r["available"] and len(r["months"]) == 3
    for key in ("income", "spending", "estimated_surplus"):
        for f in r[key]["forecast"]:
            assert f["low"] <= f["expected"] <= f["high"]
    for a, b, s in zip(
        r["income"]["forecast"], r["spending"]["forecast"], r["estimated_surplus"]["forecast"], strict=True
    ):
        assert abs(s["expected"] - (a["expected"] - b["expected"])) <= 1
    assert "not a promise" in r["explanation"]


def test_forecast_uses_trend_model_when_it_wins():
    rng = np.random.default_rng(0)
    n = 30
    income = 2_000_000 + rng.normal(0, 20_000, n)
    spending = 1_000_000 + 25_000 * np.arange(n) + rng.normal(0, 10_000, n)  # rising steadily
    r = forecast.forecast(_series(income, spending))
    sp = r["spending"]
    assert sp["method"] == "ets"
    assert sp["beats_simple_baseline_by_pct"] > 0
    assert sp["forecast"][0]["expected"] > spending[-1]


def test_forecast_falls_back_to_simple_method_for_flat_noise():
    rng = np.random.default_rng(1)
    n = 24
    r = forecast.forecast(_series(2_000_000 + rng.normal(0, 50_000, n), 1_500_000 + rng.normal(0, 50_000, n)))
    for key in ("income", "spending"):
        chosen = r[key]
        errors = chosen["candidate_errors"]
        assert errors[chosen["method"]] == min(errors.values())  # the winner really had the smallest error


def test_clusters_refuse_short_history():
    assert not clusters.cluster_months(_series([10] * 8, [5] * 8))["available"]


def test_clusters_find_two_clear_month_types():
    months = []
    for i in range(16):
        tight = i % 2 == 0
        spend = 800_000 if tight else 2_000_000
        groups = (
            {"essential": 700_000, "obligation": 0, "discretionary": 100_000, "unclear": 0, "fees": 0}
            if tight
            else {"essential": 700_000, "obligation": 0, "discretionary": 1_300_000, "unclear": 0, "fees": 0}
        )
        months.append(_month(f"2024-{i % 12 + 1:02d}" if i < 12 else f"2025-{i - 11:02d}", 2_000_000, spend, groups))
    r = clusters.cluster_months(months)
    assert r["found_clear_types"] and r["k"] == 2 and r["silhouette"] >= clusters.MIN_SILHOUETTE
    names = [c["name"] for c in r["clusters"]]
    assert names[-1].startswith("Heavy spending, more on lifestyle")
    assert sorted(len(c["months"]) for c in r["clusters"]) == [8, 8]


def test_clusters_report_no_clear_types_below_threshold(monkeypatch):
    monkeypatch.setattr(clusters, "MIN_SILHOUETTE", 0.99)
    r = clusters.cluster_months(monthly_summary(history(n=14)))
    assert r["available"] and not r["found_clear_types"] and "do not fall into clear types" in r["explanation"]


def test_trend_detects_rising_spending():
    n = 12
    spending = [1_000_000 + 30_000 * i for i in range(n)]
    r = trends.trends(_series([2_000_000] * n, spending))
    sp = next(i for i in r["items"] if i["key"] == "spending")
    assert sp["direction"] == "rising" and sp["verdict"] == "deteriorating" and sp["slope"] == 30_000
    surplus = next(i for i in r["items"] if i["key"] == "estimated_surplus")
    assert surplus["direction"] == "falling" and surplus["verdict"] == "deteriorating"
    income = next(i for i in r["items"] if i["key"] == "income")
    assert income["direction"] == "no_clear_trend" and income["verdict"] == "steady"


def test_trend_ignores_noise():
    rng = np.random.default_rng(3)
    r = trends.trends(_series(2_000_000 + rng.normal(0, 10_000, 12), 1_000_000 + rng.normal(0, 10_000, 12)))
    assert next(i for i in r["items"] if i["key"] == "spending")["direction"] == "no_clear_trend"


def test_trend_refuses_short_history():
    assert not trends.trends(_series([1] * 4, [1] * 4))["available"]
