"""Transaction explorer: filters, detail view with lineage and history, transfer toggling."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.helpers import capitec_csv

pytestmark = pytest.mark.usefixtures("db")

API = "/api/v1/transactions"


@pytest.fixture
def client():
    with TestClient(app) as c:
        assert c.post("/api/v1/imports", files={"file": ("s.csv", capitec_csv(), "text/csv")}).status_code == 201
        yield c


def _items(client, **params):
    return client.get(API, params=params).json()["items"]


def test_direction_filter(client):
    assert all(t["amount_cents"] > 0 for t in _items(client, direction="in"))
    assert all(t["amount_cents"] < 0 for t in _items(client, direction="out"))
    assert len(_items(client, direction="in")) + len(_items(client, direction="out")) == 5


def test_search_matches_merchant_and_escapes_wildcards(client):
    assert any("Employer" in t["description"] for t in _items(client, q="employer"))
    assert _items(client, q="%") == []  # a percent sign is a literal, not "match everything"
    assert _items(client, q="   ") != []  # blank search means no filter


def test_flagged_and_source_filters(client):
    tx = _items(client)[0]
    client.patch(f"{API}/{tx['id']}", json={"flag": "unfamiliar", "category": "groceries"})
    flagged = _items(client, flagged=True)
    assert [t["id"] for t in flagged] == [tx["id"]]
    assert len(_items(client, flagged=False)) == 4
    assert [t["id"] for t in _items(client, category_source="user")] == [tx["id"]]
    assert client.get(API, params={"direction": "sideways"}).status_code == 422


def test_detail_has_sources_and_history(client):
    tx = _items(client)[0]
    client.patch(f"{API}/{tx['id']}", json={"note": "  lunch  "})
    client.patch(f"{API}/{tx['id']}", json={"flag": "suspicious"})
    d = client.get(f"{API}/{tx['id']}").json()
    assert d["transaction"]["user_note"] == "lunch"
    assert d["sources"][0]["filename"] == "s.csv" and d["sources"][0]["source_type"] == "csv"
    assert [h["after"]["user_flag"] for h in d["history"]] == ["suspicious", None]  # newest first
    assert client.get(f"{API}/nope").status_code == 404


def test_unmarking_a_transfer_lets_rules_recategorise(client):
    atm = next(t for t in _items(client) if t["description"].startswith("ATM Cash Withdrawal:"))
    r = client.patch(f"{API}/{atm['id']}", json={"is_internal_transfer": True}).json()
    assert r["category"] == "internal_transfer" and r["category_source"] == "user"
    r = client.patch(f"{API}/{atm['id']}", json={"is_internal_transfer": False}).json()
    assert r["category"] == "cash" and r["category_source"] == "rule" and r["is_internal_transfer"] is False


def test_your_answer_settles_the_question_it_answers(client):
    from app.db import session_scope
    from app.models import Transaction

    tx = _items(client)[0]
    with session_scope() as s:
        row = s.get(Transaction, tx["id"])
        row.needs_review = True
        row.review_reasons = [
            "Category could not be worked out with confidence.",
            "Possible duplicate of an earlier transaction.",
        ]
    r = client.patch(f"{API}/{tx['id']}", json={"category": "groceries"}).json()
    assert r["needs_review"] is True  # the duplicate question is still open
    d = client.get(f"{API}/{tx['id']}").json()["transaction"]
    assert d["review_reasons"] == ["Possible duplicate of an earlier transaction."]
    client.patch(f"{API}/{tx['id']}", json={"mark_reviewed": True})
    assert client.get(f"{API}/{tx['id']}").json()["transaction"]["needs_review"] is False


def test_category_answer_alone_clears_review(client):
    from app.db import session_scope
    from app.models import Transaction

    tx = _items(client)[0]
    with session_scope() as s:
        row = s.get(Transaction, tx["id"])
        row.needs_review, row.review_reasons = True, ["Category could not be worked out with confidence."]
    r = client.patch(f"{API}/{tx['id']}", json={"category": "groceries"}).json()
    assert r["needs_review"] is False
