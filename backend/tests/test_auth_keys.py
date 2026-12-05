"""Access tokens signed with Supabase's asymmetric signing keys (JWKS), and attacks on them."""

import base64
import json
import secrets
import time

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from app.api import auth
from app.config import get_settings
from app.main import app

pytestmark = pytest.mark.usefixtures("db")

PROJECT = "https://abcdefgh.supabase.co"
ISSUER = f"{PROJECT}/auth/v1"
KEY = ec.generate_private_key(ec.SECP256R1())
OTHER_KEY = ec.generate_private_key(ec.SECP256R1())
LEGACY_SECRET = secrets.token_urlsafe(32)


class FakeSigningKey:
    def __init__(self, key):
        self.key = key


class FakeJWKS:
    """Stands in for the project's key endpoint: knows one public key, by its key id."""

    def __init__(self, fail: bool = False):
        self.fail = fail

    def get_signing_key_from_jwt(self, token):
        if self.fail:
            raise jwt.PyJWKClientConnectionError("network down")
        kid = jwt.get_unverified_header(token).get("kid")
        if kid != "key-1":
            raise jwt.PyJWKClientError("Unable to find a signing key that matches")
        return FakeSigningKey(KEY.public_key())


def _claims(**over):
    now = int(time.time())
    claims = {"sub": "user-es", "aud": "authenticated", "iss": ISSUER, "exp": now + 300, "role": "authenticated"}
    claims.update(over)
    return {k: v for k, v in claims.items() if v is not None}


def es_token(key=KEY, kid="key-1", **over):
    return jwt.encode(_claims(**over), key, algorithm="ES256", headers={"kid": kid})


def hs_token(secret=LEGACY_SECRET, **over):
    return jwt.encode(_claims(**over), secret, algorithm="HS256")


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("MMO_SUPABASE_URL", PROJECT)
    get_settings.cache_clear()
    monkeypatch.setattr(auth, "jwks_client", lambda url, lifespan: FakeJWKS())
    with TestClient(app) as c:
        yield c
    get_settings.cache_clear()


def _get(client, token):
    return client.get("/api/v1/imports", headers={"Authorization": f"Bearer {token}"})


def test_valid_signing_key_token(client):
    assert _get(client, es_token()).status_code == 200


def test_user_id_comes_from_the_token(client):
    r = client.get("/api/v1/account", headers={"Authorization": f"Bearer {es_token(sub='someone-else')}"})
    assert r.json()["user_id"] == "someone-else"


@pytest.mark.parametrize(
    "token",
    [
        pytest.param(lambda: es_token(iss="https://evil.supabase.co/auth/v1"), id="wrong issuer"),
        pytest.param(lambda: es_token(aud="other"), id="wrong audience"),
        pytest.param(lambda: es_token(exp=int(time.time()) - 120), id="expired"),
        pytest.param(lambda: es_token(exp=None), id="no expiry"),
        pytest.param(lambda: es_token(sub=None), id="no subject"),
        pytest.param(lambda: es_token(role="anon"), id="anonymous key, not a user"),
        pytest.param(lambda: es_token(key=OTHER_KEY), id="signed by another key"),
        pytest.param(lambda: es_token(kid="unknown"), id="unknown key id"),
        pytest.param(lambda: "not-a-token", id="garbage"),
    ],
)
def test_bad_tokens_are_refused(client, token):
    assert _get(client, token()).status_code == 401


def test_shared_secret_tokens_refused_when_only_signing_keys_configured(client):
    assert _get(client, hs_token()).status_code == 401


def test_algorithm_confusion_is_refused(client):
    """An attacker signs an HS256 token using the PUBLIC key as the shared secret."""
    public_pem = KEY.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    header = base64.urlsafe_b64encode(json.dumps({"alg": "HS256", "kid": "key-1"}).encode()).rstrip(b"=")
    body = base64.urlsafe_b64encode(json.dumps(_claims()).encode()).rstrip(b"=")
    import hashlib
    import hmac

    sig = base64.urlsafe_b64encode(hmac.new(public_pem, header + b"." + body, hashlib.sha256).digest()).rstrip(b"=")
    forged = b".".join([header, body, sig]).decode()
    assert _get(client, forged).status_code == 401


def test_unsigned_token_is_refused(client):
    header = base64.urlsafe_b64encode(json.dumps({"alg": "none"}).encode()).rstrip(b"=").decode()
    body = base64.urlsafe_b64encode(json.dumps(_claims()).encode()).rstrip(b"=").decode()
    assert _get(client, f"{header}.{body}.").status_code == 401


def test_key_endpoint_down_gives_503_not_access(client, monkeypatch):
    monkeypatch.setattr(auth, "jwks_client", lambda url, lifespan: FakeJWKS(fail=True))
    assert _get(client, es_token()).status_code == 503


def test_legacy_secret_still_works_alongside_signing_keys(client, monkeypatch):
    monkeypatch.setenv("MMO_SUPABASE_JWT_SECRET", LEGACY_SECRET)
    get_settings.cache_clear()
    assert _get(client, hs_token()).status_code == 200
    assert _get(client, es_token()).status_code == 200
    assert _get(client, hs_token(secret=secrets.token_urlsafe(32))).status_code == 401
    assert _get(client, hs_token(iss="https://evil.supabase.co/auth/v1")).status_code == 401


def test_jwks_url_is_derived_from_project_url(monkeypatch):
    monkeypatch.setenv("MMO_SUPABASE_URL", PROJECT + "/")
    get_settings.cache_clear()
    s = get_settings()
    assert s.jwt_issuer == ISSUER
    assert s.jwks_url == f"{ISSUER}/.well-known/jwks.json"
