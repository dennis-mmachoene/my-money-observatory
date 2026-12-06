import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import session_scope
from app.main import app
from app.models import AuditLog
from tests.ml_helpers import long_history_csv

pytestmark = pytest.mark.usefixtures("db")

API = "/api/v1/ml"


@pytest.fixture
def client():
    with TestClient(app) as c:
        csv = long_history_csv(n=18, big_grocery_month=17)
        assert c.post("/api/v1/imports", files={"file": ("h.csv", csv, "text/csv")}).status_code == 201
        yield c


def test_status_lists_every_model(client):
    r = client.get(f"{API}/status").json()
    names = {m["name"]: m for m in r["models"]}
    assert names["Forecast"]["ready"] and names["Forecast"]["have"] == 17  # the last month ends on the 28th
    assert names["Category learning"]["ready"]
    assert r["classifier_last_run"] is None and "disclaimer" in r


def test_categorise_dry_run_then_status(client):
    r = client.post(f"{API}/categorise", params={"dry_run": True}).json()
    assert r["available"] and r["dry_run"] and "metrics" in r
    run = client.get(f"{API}/status").json()["classifier_last_run"]
    assert run["status"] in {"accepted", "rejected"} and run["applied"] == 0


def test_user_correction_then_categorise_learns(client):
    items = client.get("/api/v1/transactions", params={"limit": 500}).json()["items"]
    spaza = sorted((t for t in items if "Zandi Spaza" in t["description"]), key=lambda t: t["posting_date"])
    for t in spaza[:8]:
        assert client.patch(f"/api/v1/transactions/{t['id']}", json={"category": "groceries"}).status_code == 200
    r = client.post(f"{API}/categorise").json()
    assert r["accepted"] and r["changed"] > 0
    after = client.get("/api/v1/transactions", params={"category": "groceries", "limit": 500}).json()["items"]
    assert sum("Zandi Spaza" in t["description"] for t in after) > 8


def test_anomalies_and_feedback_flow(client):
    r = client.get(f"{API}/anomalies", params={"days": 60}).json()
    big = next(i for i in r["transactions"] if i["amount"] == 500000)
    key = big["key"]
    assert client.post(f"{API}/anomalies/{key}/dismiss").json() == {"key": key, "status": "dismissed"}
    keys = {i["key"] for i in client.get(f"{API}/anomalies", params={"days": 60}).json()["transactions"]}
    assert key not in keys
    keys = {
        i["key"]
        for i in client.get(f"{API}/anomalies", params={"days": 60, "include_dismissed": True}).json()["transactions"]
    }
    assert key in keys
    assert client.delete(f"{API}/anomalies/{key}/feedback").json()["status"] == "open"
    keys = {i["key"] for i in client.get(f"{API}/anomalies", params={"days": 60}).json()["transactions"]}
    assert key in keys
    with session_scope() as s:
        assert len(s.scalars(select(AuditLog).where(AuditLog.entity == "anomaly")).all()) == 2


def test_bad_anomaly_key_is_rejected(client):
    assert client.post(f"{API}/anomalies/drop table/dismiss").status_code == 400
    assert client.post(f"{API}/anomalies/tx:../../x/dismiss").status_code in (400, 404)


def test_recurring_forecast_clusters_trends(client):
    rec = client.get(f"{API}/recurring").json()
    netflix = next(i for i in rec["items"] if i["category"] == "subscriptions")
    assert netflix["cadence"] == "monthly" and netflix["usual_amount"] == 9900 and netflix["status"] == "active"
    fc = client.get(f"{API}/forecast", params={"horizon": 2}).json()
    assert fc["available"] and len(fc["months"]) == 2 and "disclaimer" in fc
    cl = client.get(f"{API}/clusters").json()
    assert cl["available"] and "explanation" in cl
    tr = client.get(f"{API}/trends").json()
    assert tr["available"] and tr["months"] == 12


def test_parameter_validation(client):
    assert client.get(f"{API}/forecast", params={"horizon": 12}).status_code == 422
    assert client.get(f"{API}/trends", params={"months": 3}).status_code == 422
    assert client.get(f"{API}/anomalies", params={"days": 1}).status_code == 422


def test_empty_account_is_handled():
    with TestClient(app) as c:
        assert c.get(f"{API}/anomalies").json()["available"] is False
        assert c.get(f"{API}/forecast").json()["available"] is False
        assert c.get(f"{API}/clusters").json()["available"] is False
        assert c.get(f"{API}/recurring").json()["available"] is False
        assert c.post(f"{API}/categorise").json()["status"] == "insufficient_data"
