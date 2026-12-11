import secrets
import time

import jwt
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from tests.helpers import capitec_csv, capitec_pdf

pytestmark = pytest.mark.usefixtures("db")

# Generated per run so no secret-looking text is stored in the repository.
SECRET = secrets.token_urlsafe(32)
WRONG_SECRET = secrets.token_urlsafe(32)


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_upload_csv_then_list(client):
    r = client.post("/api/v1/imports", files={"file": ("s.csv", capitec_csv(), "text/csv")})
    assert r.status_code == 201, r.text
    assert r.json()["rows_inserted"] == 5
    assert client.get("/api/v1/imports").json()[0]["rows_inserted"] == 5
    page = client.get("/api/v1/transactions", params={"limit": 2}).json()
    assert page["total"] == 5 and len(page["items"]) == 2


def test_upload_pdf(client):
    r = client.post("/api/v1/imports", files={"file": ("s.pdf", capitec_pdf(), "application/pdf")})
    assert r.status_code == 201 and r.json()["source_type"] == "pdf"


def test_rejects_wrong_extension(client):
    r = client.post("/api/v1/imports", files={"file": ("s.exe", b"MZ", "application/octet-stream")})
    assert r.status_code == 415


def test_rejects_fake_pdf(client):
    r = client.post("/api/v1/imports", files={"file": ("s.pdf", b"not a pdf", "application/pdf")})
    assert r.status_code == 422


def test_rejects_oversize(client, monkeypatch):
    monkeypatch.setenv("MMO_MAX_UPLOAD_MB", "1")
    get_settings.cache_clear()
    r = client.post("/api/v1/imports", files={"file": ("s.csv", b"x" * (1024 * 1024 + 10), "text/csv")})
    assert r.status_code == 413


def test_without_sign_in_settings_local_mode_must_be_switched_on(client, monkeypatch):
    """Audit F2: a missing or misspelt setting must lock the API, not open it."""
    monkeypatch.setenv("MMO_ENVIRONMENT", "staging")
    monkeypatch.setenv("MMO_LOCAL_MODE", "false")
    get_settings.cache_clear()
    assert client.get("/api/v1/imports").status_code == 503


def test_local_mode_only_answers_this_computer(client, monkeypatch):
    monkeypatch.setenv("MMO_LOCAL_MODE", "true")
    get_settings.cache_clear()
    assert client.get("/api/v1/imports").status_code == 200
    # The same request arriving through a public address (for example a proxy on this machine).
    assert client.get("/api/v1/imports", headers={"host": "money.example.com"}).status_code == 503


def test_local_mode_is_refused_in_production(monkeypatch):
    monkeypatch.setenv("MMO_ENVIRONMENT", "production")
    monkeypatch.setenv("MMO_LOCAL_MODE", "true")
    get_settings.cache_clear()
    assert any("MMO_LOCAL_MODE" in p for p in get_settings().production_problems())


def test_production_without_secret_refuses(client, monkeypatch):
    monkeypatch.setenv("MMO_ENVIRONMENT", "production")
    get_settings.cache_clear()
    assert client.get("/api/v1/imports").status_code == 503


def _token(sub="user-123", aud="authenticated", exp_in=3600, secret=SECRET):
    return jwt.encode({"sub": sub, "aud": aud, "exp": int(time.time()) + exp_in}, secret, algorithm="HS256")


def test_jwt_required_when_configured(client, monkeypatch):
    monkeypatch.setenv("MMO_SUPABASE_JWT_SECRET", SECRET)
    get_settings.cache_clear()
    assert client.get("/api/v1/imports").status_code == 401
    bad = {"Authorization": f"Bearer {_token(secret=WRONG_SECRET)}"}
    assert client.get("/api/v1/imports", headers=bad).status_code == 401
    expired = {"Authorization": f"Bearer {_token(exp_in=-120)}"}
    assert client.get("/api/v1/imports", headers=expired).status_code == 401
    ok = {"Authorization": f"Bearer {_token()}"}
    assert client.get("/api/v1/imports", headers=ok).status_code == 200


def test_users_cannot_see_each_other(client, monkeypatch):
    monkeypatch.setenv("MMO_SUPABASE_JWT_SECRET", SECRET)
    get_settings.cache_clear()
    a = {"Authorization": f"Bearer {_token('alice')}"}
    b = {"Authorization": f"Bearer {_token('bob')}"}
    client.post("/api/v1/imports", headers=a, files={"file": ("s.csv", capitec_csv(), "text/csv")})
    assert client.get("/api/v1/transactions", headers=b).json()["total"] == 0
    assert client.get("/api/v1/imports", headers=b).json() == []
    assert client.get("/api/v1/transactions", headers=a).json()["total"] == 5


def test_upload_runs_in_a_worker_thread():
    """Audit F3: an async upload route would read PDFs on the event loop and freeze every user."""
    import inspect

    from app.api.routes.imports import upload_statement

    assert not inspect.iscoroutinefunction(upload_statement)


def test_too_big_bodies_are_refused_before_they_are_read(client, monkeypatch):
    """Audit F10: the size check used to run only after the whole body had arrived (and touched disk)."""
    import io

    from starlette.formparsers import MultiPartParser

    from app.api.security import BodyLimitMiddleware

    limit = 15 * 1024 * 1024
    # Statements up to the limit stay in memory: Starlette would otherwise spool anything over 1 MB to disk.
    assert MultiPartParser.spool_max_size >= limit
    big = io.BytesIO(b"0" * (limit + BodyLimitMiddleware.FORM_ROOM + 1))
    r = client.post("/api/v1/imports", files={"file": ("statement.csv", big, "text/csv")})
    assert r.status_code == 413 and "15 MB" in r.json()["detail"]
    # Ordinary JSON requests have a much smaller cap.
    r = client.post(
        "/api/v1/search", content=b'{"q": "' + b"a" * 300_000 + b'"}', headers={"content-type": "application/json"}
    )
    assert r.status_code == 413
