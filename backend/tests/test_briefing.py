"""The briefing: what is going on right now, counted from the data."""

from datetime import date

from app.analytics import metrics
from app.analytics.briefing import briefing
from tests.analytics_helpers import frame, month_of_life


def _df(extra=()):
    rows = []
    for m in range(1, 13):
        rows += month_of_life(f"2025-{m:02d}", takeaways=800)
    rows += month_of_life("2026-01", takeaways=3000)  # takeaways jump in the last complete month
    rows += [r for r in month_of_life("2026-02") if r[0] <= "2026-02-14"]  # February, half way
    rows += list(extra)
    return frame(rows)


def test_items_are_found_and_explained():
    df = _df()
    out = briefing(df, metrics.monthly_summary(df), set(), today=date(2026, 2, 16))
    kinds = [i["kind"] for i in out["items"]]
    assert out["as_of"] == "2026-02-10"
    assert "stale" not in kinds  # six days old is fine
    assert "month" in kinds and "change" in kinds
    change = next(i for i in out["items"] if i["kind"] == "change")
    assert change["title"].startswith("Takeaways") and "more in January" in change["title"]
    month = next(i for i in out["items"] if i["kind"] == "month")
    assert month["title"] == "February so far" and "By day 10 you have spent R" in month["text"]


def test_old_data_says_so():
    df = _df()
    out = briefing(df, metrics.monthly_summary(df), set(), today=date(2026, 4, 1))
    first = out["items"][0]
    assert first["kind"] == "stale" and "10 February 2026" in first["title"] and first["link"] == "/upload"


def test_regular_payments_due_soon():
    df = _df()
    out = briefing(df, metrics.monthly_summary(df), set(), today=date(2026, 2, 15))
    upcoming = next(i for i in out["items"] if i["kind"] == "upcoming")
    assert "due in the next two weeks" in upcoming["title"] and upcoming["items"]


def test_empty():
    assert briefing(frame([]), [], set()) == {"items": [], "as_of": None}
