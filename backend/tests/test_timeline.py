import pytest

from app.analytics import timeline
from tests.analytics_helpers import frame, month_of_life


def test_food_story_names_the_driver():
    df = frame(
        month_of_life("2026-01", groceries=1500, takeaways=600)
        + month_of_life("2026-04", groceries=1500, takeaways=2500)
    )
    r = timeline.compare_periods(df, ["2026-01"], ["2026-04"], "food")
    assert r["a_monthly_average"] == 210_000 and r["b_monthly_average"] == 400_000
    assert "takeaways" in r["explanation"].lower()
    assert r["by_category"][0]["category"] == "takeaways"
    assert r["by_category"][0]["b_share_pct"] == 62.5


def test_unequal_periods_use_monthly_average():
    df = frame(month_of_life("2026-01") + month_of_life("2026-02") + month_of_life("2026-03"))
    r = timeline.compare_periods(df, ["2026-01", "2026-02"], ["2026-03"], "groceries")
    assert r["a_monthly_average"] == r["b_monthly_average"] == 300_000


def test_unknown_scope():
    df = frame(month_of_life("2026-01"))
    with pytest.raises(timeline.ScopeError):
        timeline.compare_periods(df, ["2026-01"], ["2026-01"], "spaceships")


def test_trends_series():
    df = frame(month_of_life("2026-01") + month_of_life("2026-02"))
    t = timeline.category_trends(df, [{"month": "2026-01", "partial": False}, {"month": "2026-02", "partial": False}])
    assert t["series"]["groceries"] == [300_000, 300_000]
