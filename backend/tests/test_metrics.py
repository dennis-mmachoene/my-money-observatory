from datetime import date

from app.analytics import metrics
from tests.analytics_helpers import frame, month_of_life


def test_identity_holds_every_month():
    df = frame(
        month_of_life("2026-01")
        + month_of_life("2026-02")
        + [
            ("2026-02-27", "Refund: Shop", 300, "refund", "refund"),
            ("2026-02-28", "RCG Markets", -500, "investing", "capitec_pay"),
        ]
    )
    for m in metrics.monthly_summary(df):
        assert m["balance_change"] == m["income"] - m["spending"] - m["invested"] - m["moved_to_own_accounts"]


def test_refunds_reduce_spending_and_are_not_income():
    df = frame(month_of_life("2026-01") + [("2026-01-28", "Refund", 300, "refund", "refund")])
    (m,) = metrics.monthly_summary(df)
    assert m["income"] == 2_000_000
    assert m["refunds"] == 30_000
    # groceries 3000 + takeaways 1000 + netflix 99 + bolt 40 + cash 200 + fee 10 = 4349, minus refund 300
    assert m["spending"] == (4349 - 300) * 100


def test_transfers_are_neither_income_nor_spending():
    df = frame(month_of_life("2026-01"))
    (m,) = metrics.monthly_summary(df)
    assert m["moved_to_own_accounts"] == 100_000
    assert m["estimated_surplus"] == m["income"] - m["spending"]


def test_partial_months_flagged():
    df = frame(
        [
            ("2026-01-15", "x", -10, "groceries", "card_purchase"),
            ("2026-02-01", "x", -10, "groceries", "card_purchase"),
            ("2026-02-28", "x", -10, "groceries", "card_purchase"),
            ("2026-03-10", "x", -10, "groceries", "card_purchase"),
        ]
    )
    flags = {m["month"]: m["partial"] for m in metrics.monthly_summary(df)}
    assert flags == {"2026-01": True, "2026-02": False, "2026-03": True}


def test_income_analysis_detects_salary_share():
    rows = []
    for m in ["2026-01", "2026-02", "2026-03", "2026-04"]:
        rows += month_of_life(m) + [
            (f"{m}-12", "Payment Received: K Sample", 5000, "money_from_people", "incoming_payment", "K Sample")
        ]
    rows = (
        [("2025-12-31", "start", 0.01, "interest", "interest")]
        + rows
        + [("2026-05-01", "end", -1, "groceries", "card_purchase")]
    )
    df = frame(rows)
    res = metrics.income_analysis(df, metrics.monthly_summary(df))
    assert res["available"]
    salary = next(s for s in res["by_source"] if s["category"] == "salary")
    assert salary["share_pct"] == 80.0
    assert "very steady" in res["explanation"]


def test_health_needs_three_months():
    df = frame(month_of_life("2026-01"))
    assert metrics.financial_health(metrics.monthly_summary(df), df)["available"] is False


def test_health_separates_estimate_from_actual():
    rows = [("2025-12-31", "s", 0.01, "interest", "interest")]
    for m in ["2026-01", "2026-02", "2026-03"]:
        rows += month_of_life(m)
    rows += [("2026-04-01", "e", -1, "groceries", "card_purchase")]
    df = frame(rows)
    h = metrics.financial_health(metrics.monthly_summary(df), df)
    assert h["available"]
    assert h["actually_moved_to_own_accounts"] == 300_000
    assert "estimate" in h["explanation"]
    assert h["emergency_fund"]["available"] is False


def _with_coverage(rows, periods):
    df = frame(rows)
    df.attrs["coverage"] = periods
    return df


def test_a_gap_between_statements_makes_both_months_partial():
    """Audit F4: data for 1-10 Jan and 20-28 Feb used to report both months complete."""
    rows = [
        ("2026-01-02", "Pick n Pay", -100, "groceries", "card_purchase"),
        ("2026-01-09", "Pick n Pay", -100, "groceries", "card_purchase"),
        ("2026-02-21", "Pick n Pay", -100, "groceries", "card_purchase"),
        ("2026-02-27", "Pick n Pay", -100, "groceries", "card_purchase"),
    ]
    df = _with_coverage(
        rows, [(None, date(2026, 1, 1), date(2026, 1, 10)), (None, date(2026, 2, 20), date(2026, 2, 28))]
    )
    flags = {m["month"]: m["partial"] for m in metrics.monthly_summary(df)}
    assert flags == {"2026-01": True, "2026-02": True}


def test_statements_that_meet_make_complete_months_and_small_gaps_are_forgiven():
    rows = [(f"2026-0{m}-15", "Pick n Pay", -100, "groceries", "card_purchase") for m in (1, 2, 3)]
    # CSV periods start and end at transactions, so a day or two can fall between statements.
    df = _with_coverage(
        rows, [(None, date(2026, 1, 2), date(2026, 1, 30)), (None, date(2026, 2, 1), date(2026, 3, 31))]
    )
    flags = {m["month"]: m["partial"] for m in metrics.monthly_summary(df)}
    assert flags == {"2026-01": False, "2026-02": False, "2026-03": False}


def test_a_month_is_complete_only_when_every_account_in_use_covers_it():
    rows = [
        ("2026-01-15", "Pick n Pay", -100, "groceries", "card_purchase"),
        ("2026-02-15", "Pick n Pay", -100, "groceries", "card_purchase"),
        ("2026-03-15", "Pick n Pay", -100, "groceries", "card_purchase"),
    ]
    periods = [
        ("main", date(2026, 1, 1), date(2026, 3, 31)),
        # A savings account opened in February, with a statement that misses the second half of March.
        ("savings", date(2026, 2, 1), date(2026, 2, 28)),
        ("savings", date(2026, 3, 1), date(2026, 3, 14)),
    ]
    flags = {m["month"]: m["partial"] for m in metrics.monthly_summary(_with_coverage(rows, periods))}
    assert flags == {"2026-01": False, "2026-02": False, "2026-03": True}


def test_the_newest_month_is_not_called_complete_early():
    rows = [("2026-01-15", "Pick n Pay", -100, "groceries", "card_purchase")]
    df = _with_coverage(rows, [(None, date(2026, 1, 1), date(2026, 1, 29))])
    assert metrics.monthly_summary(df)[0]["partial"] is True


def test_forecasts_only_use_months_in_a_row():
    months = [{"month": m, "partial": False} for m in ("2025-01", "2025-02", "2025-04", "2025-05", "2025-06")]
    assert [m["month"] for m in metrics.consecutive_complete_months(months)] == ["2025-04", "2025-05", "2025-06"]
