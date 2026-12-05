from app.analytics import behaviour, metrics
from tests.analytics_helpers import frame, month_of_life


def history(months, **kw):
    rows = [("2025-06-30", "s", 0.01, "interest", "interest")]
    for m in months:
        rows += month_of_life(m, **kw)
    return rows


MONTHS = [f"2026-{i:02d}" for i in range(1, 13)]


def run(rows, n=6):
    df = frame(rows + [("2027-01-01", "e", -1, "groceries", "card_purchase")])
    return {s["id"]: s for s in behaviour.behaviour_signals(df, metrics.monthly_summary(df), n)["signals"]}


def test_fees_split_avoidable():
    s = run(history(MONTHS))["bank_fees"]
    by = {r["type"]: r for r in s["evidence"]["by_type"]}
    assert by["Cash withdrawal fees"]["avoidable"] and s["evidence"]["avoidable"] == 6 * 1000


def test_subscriptions_exclude_rides():
    s = run(history(MONTHS))["subscriptions"]
    names = [i["name"] for i in s["evidence"]["items"]]
    assert "Netflix" in names and "Bolt" not in names


def test_food_mix():
    s = run(history(MONTHS, groceries=1000, takeaways=3000))["food_mix"]
    assert s["evidence"]["eating_out_share_pct"] == 75.0 and s["kind"] == "watch"


def test_lifestyle_inflation_concern_when_spending_outpaces_income():
    rows = history(MONTHS[:6]) + history(MONTHS[6:], takeaways=8000)[1:]
    s = run(rows)["lifestyle_inflation"]
    assert s["kind"] == "concern" and s["evidence"]["income_growth_pct"] == 0.0


def test_payday_share_is_computed():
    s = run(history(MONTHS))["payday_spending"]
    assert 0 <= s["evidence"]["average_share_pct"] <= 100


def test_needs_two_months():
    df = frame(month_of_life("2026-01"))
    assert behaviour.behaviour_signals(df, metrics.monthly_summary(df))["available"] is False
