"""Data export and full deletion, and that they never touch another user's data."""

import csv
import io
import json
import secrets
import time
import zipfile

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import account
from app.config import get_settings
from app.db import session_scope
from app.main import app
from app.models import AnomalyFeedback, AuditLog, ModelRun, Transaction, UserRule
from tests.helpers import capitec_csv

pytestmark = pytest.mark.usefixtures("db")

SECRET = secrets.token_urlsafe(32)


def _auth(user: str) -> dict:
    token = jwt.encode({"sub": user, "aud": "authenticated", "exp": int(time.time()) + 300}, SECRET, algorithm="HS256")
    return {"Authorization": f"Bearer {token}"}


ALICE, BOB = _auth("alice"), _auth("bob")


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("MMO_SUPABASE_JWT_SECRET", SECRET)
    get_settings.cache_clear()
    with TestClient(app) as c:
        for who in (ALICE, BOB):
            r = c.post("/api/v1/imports", files={"file": ("s.csv", capitec_csv(), "text/csv")}, headers=who)
            assert r.status_code == 201
        tx = c.get("/api/v1/transactions", headers=ALICE).json()["items"][0]
        c.patch(f"/api/v1/transactions/{tx['id']}", json={"note": "checked"}, headers=ALICE)
        with session_scope() as s:
            s.add(ModelRun(user_id="alice", kind="category_classifier", status="rejected", samples=1, metrics={}))
            s.add(AnomalyFeedback(user_id="alice", anomaly_key="tx:abc", status="dismissed"))
            s.add(
                UserRule(
                    user_id="alice",
                    action="category",
                    category="groceries",
                    match_type="contains",
                    pattern="shop",
                    direction="any",
                    label="shop",
                )
            )
        yield c
    get_settings.cache_clear()


def test_summary_counts_own_rows(client):
    rows = client.get("/api/v1/account", headers=ALICE).json()["stored_rows"]
    assert rows["transactions"] == 5 and rows["imports"] == 1 and rows["transaction_sources"] == 5
    assert rows["ml_model_runs"] == 1 and rows["anomaly_feedback"] == 1 and rows["audit_log"] == 1
    assert rows["user_rules"] == 1


def test_json_export_has_everything_and_only_mine(client):
    r = client.get("/api/v1/account/export", headers=ALICE)
    assert r.status_code == 200 and r.headers["content-type"] == "application/json"
    assert "attachment" in r.headers["content-disposition"]
    data = json.loads(r.content)
    tables = data["tables"]
    assert len(tables["transactions"]) == 5
    assert {t["user_id"] for t in tables["transactions"]} == {"alice"}
    assert len(tables["transaction_sources"]) == 5
    assert tables["user_rules"][0]["pattern"] == "shop"
    assert tables["transactions"][0]["amount_cents"] is not None
    assert any(row["user_note"] == "checked" for row in tables["transactions"])
    assert "bob" not in r.text


def test_csv_export_is_a_zip_of_tables(client):
    r = client.get("/api/v1/account/export", params={"format": "csv"}, headers=ALICE)
    assert r.headers["content-type"] == "application/zip"
    zf = zipfile.ZipFile(io.BytesIO(r.content))
    names = set(zf.namelist())
    assert {"transactions.csv", "imports.csv", "audit_log.csv", "README.txt"} <= names
    rows = list(csv.DictReader(io.StringIO(zf.read("transactions.csv").decode())))
    assert len(rows) == 5 and {r["user_id"] for r in rows} == {"alice"}


def test_export_is_audited_and_rate_limited(client, monkeypatch):
    client.get("/api/v1/account/export", headers=ALICE)
    with session_scope() as s:
        assert s.scalar(select(func.count()).where(AuditLog.action == "export", AuditLog.user_id == "alice")) == 1
    monkeypatch.setenv("MMO_RATE_LIMIT_EXPORTS_PER_HOUR", "1")
    get_settings.cache_clear()
    assert client.get("/api/v1/account/export", headers=ALICE).status_code == 429


def test_export_format_validated(client):
    assert client.get("/api/v1/account/export", params={"format": "xml"}, headers=ALICE).status_code == 422


def test_audit_trail_is_own_and_newest_first(client):
    client.get("/api/v1/account/export", headers=ALICE)
    r = client.get("/api/v1/account/audit", headers=ALICE).json()
    assert r["total"] == 2
    assert [i["action"] for i in r["items"]] == ["export", "update"]
    assert client.get("/api/v1/account/audit", headers=BOB).json()["total"] == 0


def test_delete_needs_exact_confirmation(client):
    r = client.request("DELETE", "/api/v1/account", json={"confirm": "yes"}, headers=ALICE)
    assert r.status_code == 400 and account.DELETE_CONFIRMATION in r.text
    assert client.get("/api/v1/account", headers=ALICE).json()["stored_rows"]["transactions"] == 5


def test_delete_removes_everything_of_mine_and_nothing_of_bobs(client):
    bob_before = client.get("/api/v1/account", headers=BOB).json()["stored_rows"]
    r = client.request("DELETE", "/api/v1/account", json={"confirm": "Delete all my data"}, headers=ALICE)
    assert r.status_code == 200
    assert r.json()["deleted"]["transactions"] == 5
    after = client.get("/api/v1/account", headers=ALICE).json()["stored_rows"]
    assert all(v == 0 for v in after.values()), after
    assert client.get("/api/v1/account", headers=BOB).json()["stored_rows"] == bob_before
    with session_scope() as s:
        assert s.scalar(select(func.count()).select_from(Transaction).where(Transaction.user_id == "bob")) == 5
    # Alice can start again from scratch.
    r = client.post("/api/v1/imports", files={"file": ("s.csv", capitec_csv(), "text/csv")}, headers=ALICE)
    assert r.status_code == 201 and r.json()["rows_inserted"] == 5


def test_delete_requires_sign_in(client):
    assert client.request("DELETE", "/api/v1/account", json={"confirm": account.DELETE_CONFIRMATION}).status_code == 401


def test_export_and_delete_cover_every_table_with_a_user_id():
    """A new table holding someone's data must never be missed by "download" or "delete everything"."""
    from app.account import OWNED_TABLES
    from app.models import Base

    owned = {m.__tablename__ for m in OWNED_TABLES}
    with_user = {t.name for t in Base.metadata.sorted_tables if "user_id" in t.c}
    assert with_user == owned


def test_csv_export_cannot_run_spreadsheet_formulas():
    from app.account import _cell

    assert _cell('=HYPERLINK("http://x")') == '\'=HYPERLINK("http://x")'
    assert _cell("-R100 refund") == "'-R100 refund"
    assert _cell("Pick n Pay") == "Pick n Pay"
    assert _cell(-12000) == -12000  # numbers stay numbers
