"""The analyst's tools: correct, private, and every amount pre-formatted."""

import json

import pytest

from app.ai import figures
from app.ai.agent import verify_figures
from app.ai.privacy import Aliases
from app.ai.tools import HANDLERS, TOOLS, Context, money, run_tool
from tests.analytics_helpers import frame, month_of_life

PEOPLE = ("Zandi Mokoena",)


def _ctx() -> Context:
    rows = []
    for y in (2024, 2025):
        for m in range(1, 13):
            month = f"{y}-{m:02d}"
            rows += month_of_life(
                month,
                takeaways=800 + 40 * m,
                extra=[
                    (f"{month}-12", "Immediate Payment: Zandi Mokoena", -500, "family_support", "instant_payment",
                     "Zandi Mokoena"),
                ],
            )  # fmt: skip
    rows.append(("2025-12-20", "Hi-Fi Corp", -15000, "home_goods", "card_purchase", "Hi-Fi Corp"))
    df = frame(rows)
    return Context(df=df, aliases=Aliases(df))


@pytest.fixture(scope="module")
def ctx():
    return _ctx()


def test_every_defined_tool_has_a_handler():
    assert {t["name"] for t in TOOLS} == set(HANDLERS)
    for t in TOOLS:
        assert t["input_schema"]["type"] == "object" and len(t["description"]) > 20


@pytest.mark.parametrize(
    "name,args",
    [
        ("data_overview", {}),
        ("monthly_totals", {}),
        ("monthly_totals", {"from_month": "2025-01", "to_month": "2025-06"}),
        ("spending_breakdown", {}),
        ("spending_breakdown", {"period": "2025-01:2025-03"}),
        ("income_breakdown", {"period": "2025-05"}),
        ("compare_periods", {"period_a": "2025-01:2025-03", "period_b": "2025-07:2025-09", "scope": "food"}),
        ("find_transactions", {"payee": "Person 1"}),
        ("find_transactions", {"category": "takeaways", "period": "2025-03", "direction": "out", "limit": 3}),
        ("recurring_payments", {}),
        ("unusual_payments", {"days": 365}),
        ("forecast", {"horizon": 2}),
        ("financial_health", {}),
        ("habits", {}),
        ("category_trend", {"category": "takeaways", "months": 6}),
        ("briefing", {}),
        ("biggest_payments", {"period": "2025-12"}),
        ("biggest_payments", {"direction": "in", "limit": 3}),
        ("weekday_pattern", {}),
        ("balances", {"months": 3}),
        ("list_goals", {}),
    ],
)
def test_tools_run_and_never_leak_names(ctx, name, args):
    text, is_error = run_tool(ctx, name, args)
    assert not is_error, text
    data = json.loads(text)
    assert "basis" in data or "payments" in data
    for person in PEOPLE:
        assert person.lower() not in text.lower()
    assert "Immediate Payment" not in text  # raw descriptions are never sent


def test_amounts_are_formatted_and_remembered(ctx):
    text, _ = run_tool(ctx, "spending_breakdown", {"period": "2025-03"})
    data = json.loads(text)
    assert data["total_spent"].startswith("R")
    assert data["total_spent"] in ctx.figures
    groceries = next(c for c in data["by_category"] if c["category"] == "groceries")
    assert groceries["total"] == "R3 000.00"


def test_find_transactions_by_alias_totals_every_match(ctx):
    data = json.loads(run_tool(ctx, "find_transactions", {"payee": "Person 1", "limit": 2})[0])
    assert data["matching_transactions"] == 24
    assert data["total_out"] == "R12 000.00"
    assert len(data["newest"]) == 2 and data["newest"][0]["payee"] == "Person 1"


@pytest.mark.parametrize(
    "name,args,message",
    [
        ("spending_breakdown", {"period": "March"}, "must look like"),
        ("spending_breakdown", {"period": "2025-05:2025-01"}, "before it starts"),
        ("find_transactions", {"category": "yachts"}, "Unknown category"),
        ("compare_periods", {"period_a": "2025-01"}, "Give both"),
        ("category_trend", {}, "category"),
        ("no_such_tool", {}, "no tool"),
    ],
)
def test_bad_calls_return_errors_the_model_can_fix(ctx, name, args, message):
    text, is_error = run_tool(ctx, name, args)
    assert is_error and message in text


def test_money_converts_only_money_keys():
    out = money({"total": 123456, "share_pct": 12.5, "count": 3, "spending_by_group": {"fees": 1000}})
    assert out == {"total": "R1 234.56", "share_pct": 12.5, "count": 3, "spending_by_group": {"fees": "R10.00"}}


def test_rand_amounts_are_found_in_text():
    text = "You spent R1 234.56, then R1,234.56, then R500 and R 20.00; -R3 000.00 left."
    found = [(a.text, a.cents) for a in figures.amounts(text)]
    assert found == [
        ("R1 234.56", 123456),
        ("R1,234.56", 123456),
        ("R500", 50000),
        ("R 20.00", 2000),
        ("-R3 000.00", -300000),
    ]


def test_amounts_written_other_ways_are_read():
    """Audit F5: these used to be missed or raised false alarms."""
    got = {a.text: (a.cents, a.tolerance) for a in figures.amounts("R5k, R1.2 million, R1 234,56 and 9 999 rand")}
    assert got == {
        "R5k": (500000, 50000),
        "R1.2 million": (120000000, 5000000),
        "R1 234,56": (123456, 0),
        "9 999 rand": (999900, 50),
    }


def test_verify_figures():
    known = {"R1 234.56", "R500.00"}
    assert verify_figures("You spent R1 234.56 and R1234.56 and R500.", known) == []
    assert verify_figures("About R1 235 a month.", known) == []  # whole-rand rounding of a known figure
    assert verify_figures("Maybe R9 999.00 or R1 240.", known) == ["R9 999.00", "R1 240"]


def test_the_check_keeps_the_sign_and_covers_percentages():
    """Audit F5: a sign flip and an invented share used to pass."""
    known = {"-R400.00", "R1 500.00", "29.1%"}
    assert verify_figures("You paid R400 and got R1 500.", known) == []  # prose without signs is fine
    assert verify_figures("Your balance went up by R400, to -R1 500.", known) == ["-R1 500"]
    assert verify_figures("That is 29% of spending, or 41.5% with cash.", known) == ["41.5%"]
    assert verify_figures("About R1.5k a month, but not R7 thousand.", known) == ["R7 thousand"]
    assert verify_figures("You earned 9 999 rand.", known) == ["9 999 rand"]


def test_tool_results_give_their_percentages():
    assert figures.collect('{"total": "R10.00", "share_pct": 29.1, "note": "about 12% more"}') >= {
        "R10.00",
        "29.1%",
        "12%",
    }


def test_biggest_payments_and_balance(ctx):
    data = json.loads(run_tool(ctx, "biggest_payments", {"period": "2025-12", "limit": 1})[0])
    assert data["payments"][0] == {
        "date": "2025-12-20",
        "payee": "Hi-Fi Corp",
        "amount": "R15 000.00",
        "category": data["payments"][0]["category"],
    }
    bal = json.loads(run_tool(ctx, "balances", {})[0])["accounts"][0]
    assert bal["balance"].startswith("R") and bal["as_of"] == "2025-12-26"


def test_end_of_day_balance_follows_the_chain_not_the_row_order():
    import pandas as pd

    from app.analytics.balances import last_balance as _last_balance

    # Three payments on one day, listed out of order. The day ends at R700.
    day = pd.DataFrame(
        {"amount_cents": [-10000, -20000, 50000], "balance_cents": [70000, 80000, 100000], "transaction_at": [None] * 3}
    )
    assert _last_balance(day) == 70000


def test_goals_are_saved_once_and_capped():
    c = _ctx()
    assert json.loads(run_tool(c, "remember_goal", {"goal": "Save R2 000 a month"})[0])["suggested"] is True
    assert json.loads(run_tool(c, "remember_goal", {"goal": "save r2 000 a month"})[0])["suggested"] is False
    assert c.new_goals == ["Save R2 000 a month"]
    text, is_error = run_tool(c, "remember_goal", {"goal": "hi"})
    assert is_error
    c.goals = [f"goal {i}" for i in range(20)]
    text, is_error = run_tool(c, "remember_goal", {"goal": "One goal too many"})
    assert is_error and "already 20" in text


def test_goals_naming_people_are_kept_with_real_names():
    c = _ctx()
    run_tool(c, "remember_goal", {"goal": "Send Person 1 R500 every month"})
    assert c.new_goals == ["Send Zandi Mokoena R500 every month"]
    listed, _ = run_tool(c, "list_goals", {})
    assert "zandi" not in listed.lower() and "Person 1" in listed  # Claude still only sees the alias


def test_charts_are_computed_by_the_app_and_limited():
    c = _ctx()
    assert not run_tool(c, "add_chart", {"source": "spending_by_category", "period": "2025-03"})[1]
    assert not run_tool(c, "add_chart", {"source": "balance", "months": 6})[1]
    assert run_tool(c, "add_chart", {"source": "income_vs_spending"})[1]  # a third is refused
    bar, line = c.charts
    assert bar["kind"] == "bar" and bar["x"][0] == "Groceries" and bar["series"][0]["values"][0] == 300000
    assert line["kind"] == "line" and len(line["x"]) == 6
    assert run_tool(_ctx(), "add_chart", {"source": "category_trend"})[1]  # needs a category
