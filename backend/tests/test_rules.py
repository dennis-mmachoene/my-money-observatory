"""Rules the user teaches the app: applied to past and future transactions, undone cleanly."""

import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.analytics.recategorise import recategorise
from app.db import session_scope
from app.main import app
from app.ml import classifier
from app.models import AuditLog, Transaction, UserRule
from scripts import import_local_rules
from tests.ml_helpers import long_history_csv

pytestmark = pytest.mark.usefixtures("db")
DEV = "00000000-0000-0000-0000-000000000001"


@pytest.fixture
def client():
    with TestClient(app) as c:
        assert (
            c.post("/api/v1/imports", files={"file": ("h.csv", long_history_csv(n=18), "text/csv")}).status_code == 201
        )
        yield c


def _spaza(client):
    items = client.get("/api/v1/transactions", params={"q": "zandi", "limit": 500}).json()["items"]
    assert len(items) == 36
    return items


def test_rule_from_a_transaction_applies_to_every_payment_like_it(client):
    tx = _spaza(client)[0]
    body = {"action": "category", "category": "groceries", "transaction_id": tx["id"]}
    preview = client.post("/api/v1/rules/preview", json=body).json()
    assert preview["would_change"] == 36 and len(preview["examples"]) == 5
    assert "Groceries" in preview["description"]

    r = client.post("/api/v1/rules", json=body)
    assert r.status_code == 201 and r.json()["changed"] == 36
    rule = r.json()["rule"]
    assert rule["match_type"] == "merchant" and rule["direction"] == "out" and rule["transactions"] == 36
    after = _spaza(client)
    assert all(t["category"] == "groceries" and t["category_source"] == "user_rule" for t in after)
    assert all(t["rule_id"] == rule["id"] and not t["needs_review"] for t in after)  # the question is settled


def test_hand_corrections_win_over_rules(client):
    first, *_ = _spaza(client)
    client.patch(f"/api/v1/transactions/{first['id']}", json={"category": "gifts_donations"})
    client.post("/api/v1/rules", json={"action": "category", "category": "groceries", "transaction_id": first["id"]})
    cats = {t["id"]: (t["category"], t["category_source"]) for t in _spaza(client)}
    assert cats[first["id"]] == ("gifts_donations", "user")
    assert sum(1 for c in cats.values() if c == ("groceries", "user_rule")) == 35


def test_rules_apply_to_future_imports(client):
    tx = _spaza(client)[0]
    client.post("/api/v1/rules", json={"action": "category", "category": "groceries", "transaction_id": tx["id"]})
    # A longer statement with more months of the same shop arrives later.
    client.post("/api/v1/imports", files={"file": ("h2.csv", long_history_csv(n=20), "text/csv")})
    items = client.get("/api/v1/transactions", params={"q": "zandi", "limit": 500}).json()["items"]
    assert len(items) == 40 and all(t["category"] == "groceries" for t in items)


def test_deleting_a_rule_puts_rows_back_on_the_built_in_rules(client):
    tx = _spaza(client)[0]
    rule = client.post(
        "/api/v1/rules", json={"action": "category", "category": "groceries", "transaction_id": tx["id"]}
    ).json()["rule"]
    r = client.delete(f"/api/v1/rules/{rule['id']}")
    assert r.status_code == 200 and r.json()["changed"] == 36
    after = _spaza(client)
    assert all(
        t["category"] == "uncategorised" and t["category_source"] == "rule" and t["rule_id"] is None for t in after
    )
    assert client.get("/api/v1/rules").json()["rules"] == []


def test_own_account_rules(client):
    tx = _spaza(client)[0]
    client.post("/api/v1/rules", json={"action": "own_account", "transaction_id": tx["id"]})
    after = _spaza(client)
    assert all(t["is_internal_transfer"] and t["category"] == "internal_transfer" for t in after)
    # Changing the answer to "not my own account" undoes it: same pattern, so the rule is updated.
    r = client.post("/api/v1/rules", json={"action": "not_own_account", "transaction_id": tx["id"]})
    assert r.json()["rule"]["action"] == "not_own_account"
    assert len(client.get("/api/v1/rules").json()["rules"]) == 1
    assert all(not t["is_internal_transfer"] and t["category"] == "uncategorised" for t in _spaza(client))


def test_a_spending_category_never_lands_on_money_in(client):
    r = client.post(
        "/api/v1/rules", json={"action": "category", "category": "groceries", "pattern": "payroll", "direction": "any"}
    )
    assert r.status_code == 201 and r.json()["changed"] == 0
    salary = client.get("/api/v1/transactions", params={"q": "payroll"}).json()["items"]
    assert salary and all(t["category"] == "salary" for t in salary)


def test_text_rules_and_validation(client):
    assert (
        client.post("/api/v1/rules", json={"action": "category", "category": "groceries", "pattern": "ab"}).status_code
        == 400
    )
    assert (
        client.post("/api/v1/rules", json={"action": "category", "category": "yachts", "pattern": "zandi"}).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/rules", json={"action": "category", "category": "groceries", "transaction_id": "nope"}
        ).status_code
        == 404
    )
    assert client.post("/api/v1/rules", json={"action": "explode", "pattern": "zandi"}).status_code == 422
    r = client.post("/api/v1/rules", json={"action": "category", "category": "groceries", "pattern": "Zandi"})
    assert r.json()["changed"] == 36 and r.json()["rule"]["match_type"] == "contains"


def test_a_merchant_rule_beats_a_text_rule(client):
    tx = _spaza(client)[0]
    client.post("/api/v1/rules", json={"action": "category", "category": "takeaways", "pattern": "spaza"})
    client.post("/api/v1/rules", json={"action": "category", "category": "groceries", "transaction_id": tx["id"]})
    assert {t["category"] for t in _spaza(client)} == {"groceries"}


def test_rerunning_the_built_in_rules_keeps_user_rules(client):
    tx = _spaza(client)[0]
    client.post("/api/v1/rules", json={"action": "category", "category": "groceries", "transaction_id": tx["id"]})
    with session_scope() as s:
        recategorise(s, DEV)
    assert {t["category_source"] for t in _spaza(client)} == {"user_rule"}


def test_the_learning_model_never_overrides_a_rule(client):
    tx = _spaza(client)[0]
    client.post("/api/v1/rules", json={"action": "category", "category": "groceries", "transaction_id": tx["id"]})
    with session_scope() as s:
        ts = classifier.training_set(s, DEV)
        assert sum(1 for t in ts.rows if t.category_source == "user_rule") == 36  # learned from, with weight 2
        assert classifier.WEIGHTS["user_rule"] == 2.0
        classifier.train_and_apply(s, DEV)
    assert {t["category_source"] for t in _spaza(client)} == {"user_rule"}


def test_rules_are_private_and_audited(client, monkeypatch):
    tx = _spaza(client)[0]
    rule = client.post(
        "/api/v1/rules", json={"action": "category", "category": "groceries", "transaction_id": tx["id"]}
    ).json()["rule"]
    with session_scope() as s:
        s.execute(UserRule.__table__.update().where(UserRule.id == rule["id"]).values(user_id="someone-else"))
    assert client.delete(f"/api/v1/rules/{rule['id']}").status_code == 404
    assert client.get("/api/v1/rules").json()["rules"] == []
    with session_scope() as s:
        actions = list(s.scalars(select(AuditLog.action).where(AuditLog.entity == "rule")))
    assert actions == ["create"]


def test_one_time_import_of_local_rules(client, tmp_path, capsys):
    f = tmp_path / "local_rules.json"
    f.write_text(
        json.dumps(
            [
                {"pattern": "zandi\\s+spaza", "category": "groceries"},
                {"pattern": "secret person name", "category": "yachts"},
                {"pattern": "(", "category": "groceries"},
            ]
        )
    )
    assert import_local_rules.main(["--user", DEV, "--file", str(f)]) == 0
    out = capsys.readouterr().out
    assert "Added 1 rule(s)" in out and "36 transaction(s) updated" in out
    assert "secret person name" not in out and "zandi" not in out  # patterns never printed
    assert "entry 2: unknown category" in out and "entry 3:" in out
    assert {t["category"] for t in _spaza(client)} == {"groceries"}
    rules = client.get("/api/v1/rules").json()["rules"]
    assert rules[0]["source"] == "imported" and rules[0]["match_type"] == "regex"
    # Running it again changes nothing.
    assert import_local_rules.main(["--user", DEV, "--file", str(f)]) == 0
    assert "Added 0 rule(s)" in capsys.readouterr().out
    with session_scope() as s:
        assert s.scalar(select(func.count()).select_from(UserRule)) == 1


def test_regex_rules_cannot_be_created_through_the_api(client):
    r = client.post("/api/v1/rules", json={"action": "category", "category": "groceries", "pattern": "(a+)+$"})
    assert r.status_code == 201 and r.json()["rule"]["match_type"] == "contains"  # taken as plain text, not a pattern
    with session_scope() as s:
        assert s.scalar(select(func.count()).where(Transaction.category_source == "user_rule")) == 0
