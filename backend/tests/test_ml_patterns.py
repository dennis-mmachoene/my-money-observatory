"""Recurring payments, unusual payments and month spikes."""

import pandas as pd

from app.analytics.metrics import monthly_summary
from app.ml import anomalies, recurring
from tests.analytics_helpers import frame
from tests.ml_helpers import history


def _item(result, merchant, direction="out"):
    return next(i for i in result["items"] if i["merchant"] == merchant and i["direction"] == direction)


def test_recurring_finds_subscription_salary_and_habit():
    r = recurring.detect(history())
    netflix = _item(r, "Netflix")
    assert netflix["cadence"] == "monthly" and netflix["amount_type"] == "fixed"
    assert netflix["kind"] == "subscription_or_bill" and netflix["status"] == "active"
    assert netflix["usual_amount"] == 9900 and netflix["monthly_cost"] == 9900
    salary = _item(r, "Employer", "in")
    assert salary["kind"] == "regular_income" and salary["cadence"] == "monthly"
    groceries = _item(r, "Pick N Pay")
    assert groceries["cadence"] == "weekly" and groceries["kind"] == "habit"


def test_recurring_ignores_irregular_and_rare_payments():
    df = history(
        extra=[
            ("2024-02-03", "Gift Shop", -300, "gifts_donations", "card_purchase", "Gift Shop"),
            ("2024-07-19", "Gift Shop", -250, "gifts_donations", "card_purchase", "Gift Shop"),
            ("2025-03-02", "Gift Shop", -280, "gifts_donations", "card_purchase", "Gift Shop"),
            ("2024-05-01", "Once Off", -900, "home_goods", "card_purchase", "Once Off"),
        ]
    )
    merchants = {i["merchant"] for i in recurring.detect(df)["items"]}
    assert "Gift Shop" not in merchants and "Once Off" not in merchants


def test_recurring_detects_stopped_and_price_change():
    rows = [
        (f"2024-{m:02d}-05", "Gym", -300 if m < 6 else -350, "sport_fitness", "debit_order", "Gym") for m in range(1, 9)
    ]
    rows += [(f"2025-{m:02d}-01", "Pick n Pay", -500, "groceries", "card_purchase", "Pick n Pay") for m in range(1, 7)]
    r = recurring.detect(frame(rows))
    gym = _item(r, "Gym")
    assert gym["status"] == "stopped" and gym["next_expected"] is None
    assert gym["amount_change"] == {"from": 30000, "to": 35000, "date": "2024-06-05"}
    assert "stopped" in gym["explanation"]
    assert r["as_of"] == "2025-06-01"


def test_one_off_amount_is_not_a_price_change():
    amounts = [99, 99, 99, 199, 99, 99]
    rows = [
        (f"2024-{m:02d}-05", "Spotify", -a, "subscriptions", "recurring_card", "Spotify")
        for m, a in enumerate(amounts, 1)
    ]
    assert _item(recurring.detect(frame(rows)), "Spotify")["amount_change"] is None


def test_robust_statistics_flag_a_huge_grocery_shop_only():
    big = ("2025-05-20", "Pick n Pay", -6000, "groceries", "card_purchase", "Pick n Pay")
    df = history(extra=[big])
    result = anomalies.detect(df, monthly_summary(df), None, set())
    flagged = [i for i in result["transactions"] if "robust_statistics" in i["detectors"]]
    assert [i["amount"] for i in flagged] == [600000]
    assert "times your usual Groceries payment" in flagged[0]["explanation"]


def test_small_amounts_are_never_flagged():
    tiny = ("2025-05-20", "KFC", -190, "takeaways", "card_purchase", "KFC")  # big for KFC, but under R200
    df = history(extra=[tiny])
    result = anomalies.detect(df, monthly_summary(df), None, set())
    assert all(i["amount"] >= anomalies.MIN_FLAG_CENTS for i in result["transactions"])


def test_isolation_forest_needs_enough_payments():
    df = history(n=6)
    out = anomalies.outflows(df)
    assert len(out) < 200
    _, info = anomalies.isolation_flags(out)
    assert info["used"] is False and "200" in info["reason"]


def test_isolation_forest_flags_a_strange_payment_with_reasons():
    odd = ("2025-05-14", "Luxury Watches Sandton", -9500, "clothing", "card_purchase", "Luxury Watches Sandton")
    df = history(n=24, extra=[odd])
    result = anomalies.detect(df, monthly_summary(df), None, set())
    assert result["isolation_forest"]["used"]
    hit = next(i for i in result["transactions"] if i["merchant"] == "Luxury Watches Sandton")
    assert "isolation_forest" in hit["detectors"]
    assert "a merchant you rarely or never pay" in hit["reasons"]


def test_known_debit_orders_are_not_flagged():
    df = history(n=24)
    known = recurring.detect(df)["items"]
    result = anomalies.detect(df, monthly_summary(df), None, set(), recurring_items=known)
    assert not [i for i in result["transactions"] if i["merchant"] == "Medical Aid"]


def test_dismissed_items_are_hidden():
    big = ("2025-05-20", "Pick n Pay", -6000, "groceries", "card_purchase", "Pick n Pay")
    df = history(extra=[big])
    first = anomalies.detect(df, monthly_summary(df), None, set())
    key = next(i["key"] for i in first["transactions"] if i["amount"] == 600000)
    again = anomalies.detect(df, monthly_summary(df), None, {key})
    assert key not in {i["key"] for i in again["transactions"]}


def test_window_limits_reported_transactions():
    big = ("2024-03-20", "Pick n Pay", -6000, "groceries", "card_purchase", "Pick n Pay")
    df = history(extra=[big])
    since = df["posting_date"].max() - pd.Timedelta(days=90)
    result = anomalies.detect(df, monthly_summary(df), since, set())
    assert all(pd.Timestamp(i["date"]) >= since for i in result["transactions"])


def test_month_spike():
    party = [("2025-05-12", "KFC", -1500, "takeaways", "card_purchase", "KFC")]
    df = history(extra=party)
    spikes = anomalies.month_spikes(df, monthly_summary(df))
    spike = next(s for s in spikes if s["category"] == "takeaways")
    assert spike["month"] == "2025-05" and spike["key"] == "spike:takeaways:2025-05"
    assert spike["amount"] > spike["typical"] * anomalies.SPIKE_RATIO
