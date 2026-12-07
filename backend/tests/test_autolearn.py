"""The category model learns by itself after uploads, corrections and rule changes."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import get_settings
from app.db import session_scope
from app.main import app
from app.ml import autolearn, classifier
from app.models import ModelRun, Transaction
from tests.helpers import ACCOUNT, capitec_csv

pytestmark = pytest.mark.usefixtures("db")


def statement(months: range, shop: str = "Pick n Pay Pretoria") -> bytes:
    rows, bal, n = [], 0.0, 0

    def add(day, desc, parent, cat, amount):
        nonlocal bal, n
        n += 1
        bal += amount
        money_in = f"{amount:.2f}" if amount > 0 else ""
        money_out = f"{amount:.2f}" if amount < 0 else ""
        rows.append(f"{n},{ACCOUNT},{day},{day} 10:00,{desc},X,{parent},{cat},{money_in},{money_out},,{bal:.2f}")

    for m in months:
        mm = f"2026-{m:02d}"
        for day in ("03", "10", "17", "24"):
            add(f"{mm}-{day}", f"{shop} (Card 1234)", "Food", "Groceries", -300.00)
        add(f"{mm}-12", "Online Purchase: Mystery Traders (Card 1234)", "Other", "Other", -99.00)
        add(f"{mm}-25", "Payment Received: Acme Payroll Transfer", "Other Income", "Wage", 9000.00)
    return capitec_csv(rows)


def runs() -> list[ModelRun]:
    with session_scope() as s:
        rows = s.scalars(select(ModelRun).order_by(ModelRun.created_at)).all()
        s.expunge_all()
        return rows


def triggers() -> list[str]:
    return [r.metrics.get("trigger") for r in runs()]


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("MMO_AUTO_LEARN", "true")
    get_settings.cache_clear()
    with TestClient(app) as c:
        yield c


def upload(c, data: bytes, name: str = "s.csv"):
    r = c.post("/api/v1/imports", files={"file": (name, data, "text/csv")})
    assert r.status_code == 201, r.text
    return r.json()


def test_an_upload_with_new_transactions_starts_learning(client):
    upload(client, statement(range(1, 4)))
    assert triggers() == ["upload"]
    assert client.get("/api/v1/ml/status").json()["classifier_last_run"]["trigger"] == "upload"
    assert client.get("/api/v1/ml/status").json()["learns_automatically"] is True


def test_the_same_statement_again_does_not_retrain(client):
    data = statement(range(1, 4))
    upload(client, data)
    upload(client, data, "again.csv")  # nothing new
    assert triggers() == ["upload"]


def test_every_upload_with_new_rows_is_learned(client):
    upload(client, statement(range(1, 4)))
    upload(client, statement(range(4, 7), shop="Checkers Hyper"))
    assert triggers() == ["upload", "upload"]


def test_a_few_corrections_start_learning(client):
    upload(client, statement(range(1, 4)))
    with session_scope() as s:
        ids = s.scalars(select(Transaction.id).where(Transaction.merchant.ilike("%mystery%"))).all()
    assert len(ids) == 3
    for i in ids:
        assert client.patch(f"/api/v1/transactions/{i}", json={"category": "home_goods"}).status_code == 200
    assert triggers() == ["upload"]  # 3 corrections: not yet
    more = client.get("/api/v1/transactions", params={"q": "Pick", "limit": 2}).json()["items"]
    for t in more:
        client.patch(f"/api/v1/transactions/{t['id']}", json={"category": "restaurants"})
    assert triggers() == ["upload", "correction"]  # the fifth correction


def test_a_note_alone_does_not_count_as_a_correction(client):
    upload(client, statement(range(1, 4)))
    items = client.get("/api/v1/transactions", params={"limit": 6}).json()["items"]
    for t in items:
        client.patch(f"/api/v1/transactions/{t['id']}", json={"note": "checked"})
    assert triggers() == ["upload"]


def test_a_rule_that_changes_many_rows_starts_learning(client):
    upload(client, statement(range(1, 4)))
    t = client.get("/api/v1/transactions", params={"q": "Mystery", "limit": 1}).json()["items"][0]
    client.patch(f"/api/v1/transactions/{t['id']}", json={"category": "home_goods"})
    r = client.post("/api/v1/rules", json={"action": "category", "category": "groceries", "pattern": "pick n pay"})
    assert r.status_code == 201 and r.json()["changed"] >= 5
    assert triggers() == ["upload", "correction"]
    rule_id = r.json()["rule"]["id"]
    assert client.delete(f"/api/v1/rules/{rule_id}").status_code == 200
    assert triggers() == ["upload", "correction", "rule_removed"]


def test_switched_off(monkeypatch):
    monkeypatch.setenv("MMO_AUTO_LEARN", "false")
    get_settings.cache_clear()
    with TestClient(app) as c:
        upload(c, statement(range(1, 4)))
        assert c.get("/api/v1/ml/status").json()["learns_automatically"] is False
    assert runs() == []


def test_a_failure_never_breaks_anything(client, monkeypatch):
    def boom(*_, **__):
        raise RuntimeError("model exploded")

    monkeypatch.setattr(classifier, "train_and_apply", boom)
    upload(client, statement(range(1, 4)))  # the upload itself still succeeds
    assert autolearn.learn("00000000-0000-0000-0000-000000000001", "upload") is None
    assert runs() == []


def test_unknown_trigger_is_ignored(client):
    assert autolearn.learn("someone", "because") is None
