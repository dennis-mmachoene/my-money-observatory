import time

import jwt
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from tests.helpers import ACCOUNT, capitec_csv

pytestmark = pytest.mark.usefixtures("db")


def multi_month_csv() -> bytes:
    rows, bal, n = [], 0.0, 0

    def add(day, desc, cat_parent, cat, amount, fee=False):
        nonlocal bal, n
        n += 1
        bal += amount
        money_in = f"{amount:.2f}" if amount > 0 and not fee else ""
        money_out = f"{amount:.2f}" if amount < 0 and not fee else ""
        fee_col = f"{amount:.2f}" if fee else ""
        rows.append(
            f"{n},{ACCOUNT},{day},{day} 10:00,{desc},X,{cat_parent},{cat},{money_in},{money_out},{fee_col},{bal:.2f}"
        )

    add("2025-12-31", "Interest Received", "Interest", "Interest", 0.10)
    for m in range(1, 8):
        mm = f"2026-{m:02d}"
        add(f"{mm}-02", "Pick n Pay Pretoria (Card 1234)", "Food", "Groceries", -800.00)
        add(f"{mm}-05", "Online Purchase: Uber Eats Johannesburg (Card 1234)", "Food", "Takeaways", -150.00 * m)
        add(f"{mm}-08", "ATM Cash Withdrawal: Absa Pretoria", "Cash", "Cash Withdrawal", -300.00)
        add(f"{mm}-08", "ATM Cash Withdrawal Fee", "Fees", "Fees", -10.00, fee=True)
        add(f"{mm}-25", "Payment Received: Acme Payroll Transfer 123", "Other Income", "Wage", 9000.00)
    add("2026-08-01", "Pick n Pay Pretoria (Card 1234)", "Food", "Groceries", -50.00)
    return capitec_csv(rows)


@pytest.fixture
def client():
    with TestClient(app) as c:
        assert c.post("/api/v1/imports", files={"file": ("s.csv", multi_month_csv(), "text/csv")}).status_code == 201
        yield c


def test_overview(client):
    r = client.get("/api/v1/analytics/overview", params={"months": 6}).json()
    assert r["income"]["available"] and r["spending"]["available"]
    assert r["income"]["by_source"][0]["category"] == "salary"
    assert "disclaimer" in r


def test_monthly_identity(client):
    for m in client.get("/api/v1/analytics/monthly").json()["months"]:
        assert m["balance_change"] == m["income"] - m["spending"] - m["invested"] - m["moved_to_own_accounts"]


def test_behaviour(client):
    ids = {s["id"] for s in client.get("/api/v1/analytics/behaviour").json()["signals"]}
    assert {"bank_fees", "cash_withdrawals", "food_mix"} <= ids


def test_compare(client):
    r = client.get("/api/v1/analytics/compare", params={"a": "2026-01", "b": "2026-07", "scope": "food"}).json()
    assert r["b_monthly_average"] > r["a_monthly_average"]
    assert client.get("/api/v1/analytics/compare", params={"a": "2026-13", "b": "2026-07"}).status_code == 400
    assert (
        client.get("/api/v1/analytics/compare", params={"a": "2026-01", "b": "2026-02", "scope": "x"}).status_code
        == 400
    )


def test_user_correction_survives_recategorise_and_is_audited(client):
    tx = client.get("/api/v1/transactions", params={"category": "cash", "limit": 1}).json()["items"][0]
    r = client.patch(f"/api/v1/transactions/{tx['id']}", json={"category": "family_support", "note": "for Mama"})
    assert r.status_code == 200 and r.json()["category_source"] == "user"
    client.post("/api/v1/analytics/recategorise")
    again = client.get("/api/v1/transactions", params={"category": "family_support"}).json()
    assert again["total"] == 1 and again["items"][0]["user_note"] == "for Mama"
    from sqlalchemy import select

    from app.db import session_scope
    from app.models import AuditLog

    with session_scope() as s:
        log = s.scalars(select(AuditLog)).all()
        assert len(log) == 1 and log[0].before["category"] == "cash" and log[0].after["category"] == "family_support"


def test_bad_category_rejected(client):
    tx = client.get("/api/v1/transactions", params={"limit": 1}).json()["items"][0]
    assert client.patch(f"/api/v1/transactions/{tx['id']}", json={"category": "yachts"}).status_code == 400


def test_cannot_edit_another_users_transaction(client, monkeypatch):
    tx = client.get("/api/v1/transactions", params={"limit": 1}).json()["items"][0]
    secret = "test-secret-at-least-32-characters-long!!"
    monkeypatch.setenv("MMO_SUPABASE_JWT_SECRET", secret)
    get_settings.cache_clear()
    token = jwt.encode({"sub": "mallory", "aud": "authenticated", "exp": int(time.time()) + 60}, secret, "HS256")
    r = client.patch(
        f"/api/v1/transactions/{tx['id']}", json={"category": "groceries"}, headers={"Authorization": f"Bearer {token}"}
    )
    assert r.status_code == 404
