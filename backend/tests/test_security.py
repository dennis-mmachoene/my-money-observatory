"""Security headers, rate limits, production safety checks and upload hardening."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.security import RateLimiter, SecurityMiddleware, limiter, rate_limit
from app.config import Settings, get_settings
from app.etl.extract.capitec_pdf import PdfFormatError, extract_capitec_pdf
from app.etl.service import safe_filename
from app.main import app
from tests.helpers import capitec_csv, capitec_pdf


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def test_security_headers_on_api_responses(client):
    r = client.get("/api/v1/imports")
    h = r.headers
    assert h["x-content-type-options"] == "nosniff"
    assert h["x-frame-options"] == "DENY"
    assert h["referrer-policy"] == "no-referrer"
    assert h["cache-control"] == "no-store"
    assert "default-src 'none'" in h["content-security-policy"]
    assert len(h["x-request-id"]) == 16
    assert "strict-transport-security" not in h  # only in production
    assert "server" not in h


def test_headers_on_errors_too(client):
    r = client.get("/api/v1/transactions/does-not-exist-route/x")
    assert r.status_code in (404, 405)
    assert r.headers["x-content-type-options"] == "nosniff"


def test_hsts_in_production():
    tiny = FastAPI()

    @tiny.get("/x")
    def x():
        return {}

    wrapped = SecurityMiddleware(tiny, production=True)
    with TestClient(wrapped) as c:
        assert c.get("/x").headers["strict-transport-security"].startswith("max-age=")


def test_validation_errors_do_not_echo_input(client):
    secret_text = "MY-SECRET-NOTE-123"
    r = client.patch("/api/v1/transactions/x", json={"flag": secret_text})
    assert r.status_code == 422
    assert secret_text not in r.text
    assert r.json()["detail"][0]["field"].endswith("flag")


def test_rate_limiter_window():
    now = [0.0]
    rl = RateLimiter(clock=lambda: now[0])
    assert all(rl.check("b", "u", 3, 60) is None for _ in range(3))
    wait = rl.check("b", "u", 3, 60)
    assert wait is not None and 1 <= wait <= 61
    assert rl.check("b", "other-user", 3, 60) is None  # per user
    assert rl.check("other-bucket", "u", 3, 60) is None  # per bucket
    now[0] = 61
    assert rl.check("b", "u", 3, 60) is None  # window moved on


def test_upload_rate_limit_returns_429(client, monkeypatch):
    monkeypatch.setenv("MMO_RATE_LIMIT_UPLOADS_PER_HOUR", "2")
    get_settings.cache_clear()
    files = {"file": ("s.csv", capitec_csv(), "text/csv")}
    assert client.post("/api/v1/imports", files=files).status_code == 201
    assert client.post("/api/v1/imports", files=files).status_code == 201
    r = client.post("/api/v1/imports", files=files)
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0
    assert client.get("/api/v1/imports").status_code == 200  # other endpoints still work


def test_general_rate_limit(client, monkeypatch):
    monkeypatch.setenv("MMO_RATE_LIMIT_REQUESTS_PER_MINUTE", "5")
    get_settings.cache_clear()
    codes = [client.get("/api/v1/imports").status_code for _ in range(7)]
    assert codes[:5] == [200] * 5 and codes[5:] == [429, 429]
    assert client.get("/api/health").status_code == 200  # health checks are never limited


def test_rate_limit_dependency_names_bucket():
    assert rate_limit("uploads").__name__ == "rate_limit_uploads"
    with pytest.raises(KeyError):
        rate_limit("nope")
    limiter.reset()


def _prod(**kw):
    base = {
        "environment": "production",
        "supabase_url": "https://abc.supabase.co",
        "database_url": "postgresql+psycopg://u:p@db.example.com:5432/postgres?sslmode=require",
        "cors_origins": ["https://money.example.com"],
    }
    return Settings(**{**base, **kw})


def test_safe_production_settings_pass():
    assert _prod().production_problems() == []
    assert Settings(environment="development").production_problems() == []


@pytest.mark.parametrize(
    ("override", "fragment"),
    [
        ({"supabase_url": None}, "MMO_SUPABASE_URL"),
        ({"supabase_url": "http://abc.supabase.co"}, "https"),
        ({"database_url": "sqlite:///x.db"}, "Postgres"),
        ({"database_url": "postgresql+psycopg://u:p@h/db"}, "sslmode"),
        ({"cors_origins": ["*"]}, "CORS"),
        ({"cors_origins": ["http://localhost:5173"]}, "CORS"),
    ],
)
def test_unsafe_production_settings_are_caught(override, fragment):
    problems = _prod(**override).production_problems()
    assert any(fragment in p for p in problems), problems


def test_api_refuses_to_start_with_unsafe_production_settings(monkeypatch):
    monkeypatch.setenv("MMO_ENVIRONMENT", "production")
    monkeypatch.setenv("MMO_DATABASE_URL", "sqlite:///x.db")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="Refusing to start"), TestClient(app):
        pass


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("C:\\Users\\me\\statement.csv", "statement.csv"),
        ("../../etc/passwd.csv", "passwd.csv"),
        ("bad\x00name.pdf", "bad_name.pdf"),
        ("", "statement"),
        ("  .csv  ", "csv"),
    ],
)
def test_safe_filename(raw, clean):
    assert safe_filename(raw) == clean


def test_long_filename_keeps_extension():
    name = safe_filename("x" * 400 + ".csv")
    assert len(name) == 200 and name.endswith(".csv")


def test_stored_filename_is_cleaned(client):
    r = client.post("/api/v1/imports", files={"file": ("..\\..\\evil|name?.csv", capitec_csv(), "text/csv")})
    assert r.status_code == 201
    assert client.get("/api/v1/imports").json()[0]["filename"] == "evil_name_.csv"


def test_pdf_page_cap():
    with pytest.raises(PdfFormatError, match="limit is 0"):
        extract_capitec_pdf(capitec_pdf(), max_pages=0)


def test_upload_of_disguised_file_is_refused(client):
    r = client.post("/api/v1/imports", files={"file": ("s.pdf", b"MZ\x90\x00 not a pdf", "application/pdf")})
    assert r.status_code == 422


def test_routes_need_a_signed_in_user_when_auth_is_configured(client, monkeypatch):
    monkeypatch.setenv("MMO_SUPABASE_URL", "https://abc.supabase.co")
    get_settings.cache_clear()
    for method, path in [
        ("get", "/api/v1/imports"),
        ("get", "/api/v1/transactions"),
        ("get", "/api/v1/analytics/overview"),
        ("get", "/api/v1/analytics/categories"),
        ("get", "/api/v1/ml/status"),
        ("get", "/api/v1/account"),
        ("get", "/api/v1/account/export"),
        ("delete", "/api/v1/account"),
    ]:
        assert getattr(client, method)(path).status_code == 401, path


@pytest.fixture(autouse=True)
def _dependency_cleanup():
    yield
    app.dependency_overrides.clear()
    get_settings.cache_clear()
