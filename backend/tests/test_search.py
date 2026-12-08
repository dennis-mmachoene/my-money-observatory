"""Search across your money."""

import pytest
from fastapi.testclient import TestClient

from app.api.routes.search import looks_like_question
from app.main import app
from tests.test_analyst_api import PERSON, statement

pytestmark = pytest.mark.usefixtures("db")


@pytest.fixture
def client():
    with TestClient(app) as c:
        assert c.post("/api/v1/imports", files={"file": ("s.csv", statement(), "text/csv")}).status_code == 201
        yield c


def test_search_finds_a_shop_with_totals(client):
    r = client.get("/api/v1/search", params={"q": "pick n pay"}).json()
    assert r["matches"] == 7 and r["total_out"] == 560000 and r["total_in"] == 0
    assert r["payees"][0]["transactions"] == 7
    assert r["first_date"] == "2026-01-02" and r["last_date"] == "2026-07-02"
    assert len(r["recent"]) == 7 and r["recent"][0]["date"] == "2026-07-02"
    assert r["looks_like_question"] is False


def test_search_finds_a_person_and_a_category(client):
    assert client.get("/api/v1/search", params={"q": "zandi"}).json()["payees"][0]["name"] == PERSON
    r = client.get("/api/v1/search", params={"q": "groceries"}).json()
    assert r["categories"] == [{"key": "groceries", "label": "Groceries"}] and r["matches"] == 7


def test_search_with_no_matches(client):
    r = client.get("/api/v1/search", params={"q": "yacht club"}).json()
    assert r["matches"] == 0 and r["payees"] == [] and r["first_date"] is None


def test_validation(client):
    assert client.get("/api/v1/search", params={"q": "x"}).status_code == 422


@pytest.mark.parametrize(
    "text,expected",
    [
        ("how much did I spend on fuel", True),
        ("why was March expensive?", True),
        ("am I saving enough", True),
        ("woolworths", False),
        ("is", False),
        ("pick n pay?", True),
    ],
)
def test_questions_are_recognised(text, expected):
    assert looks_like_question(text) is expected


def test_balances_come_from_the_statement(client):
    r = client.get("/api/v1/analytics/balances").json()
    (account,) = r["accounts"]
    assert account["as_of"] == "2026-07-25" and account["account"].endswith(account["account"][-4:])
    assert account["month_end"][-1] == {"month": "2026-07", "balance": account["balance"]}
    assert account["balance"] == 7 * (9000_00 - 800_00 - 500_00)  # the statement's running balance
