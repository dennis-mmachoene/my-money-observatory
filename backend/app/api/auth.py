"""Authentication: verifies Supabase access tokens (JWT) on every request.

Two ways to verify, chosen by configuration:

1. Signing keys (recommended). With MMO_SUPABASE_URL set, tokens must be signed
   with one of the project's asymmetric keys (ES256 or RS256), published at
   <project>/auth/v1/.well-known/jwks.json. The public keys are fetched and cached.
   The issuer must be the project's auth URL. A revoked key disappears from the
   key list, so its tokens stop working without any change here.
2. Legacy shared secret. With only MMO_SUPABASE_JWT_SECRET set, HS256 tokens are
   verified with that secret.

Each method accepts only its own algorithms, so a token cannot switch method by
changing its header (the "algorithm confusion" attack). Tokens must carry an
expiry, the expected audience, and a subject (the user id).

In development, when neither is configured, requests run as a fixed local dev
user so the API can be exercised without a Supabase project. That shortcut is
refused in production.
"""

from __future__ import annotations

import logging
from functools import lru_cache

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import Settings, get_settings

log = logging.getLogger(__name__)
bearer = HTTPBearer(auto_error=False)

ASYMMETRIC_ALGORITHMS = ["ES256", "RS256"]
LEGACY_ALGORITHMS = ["HS256"]
REQUIRED_CLAIMS = ["exp", "sub", "aud"]
LEEWAY_SECONDS = 30


class CurrentUser:
    def __init__(self, user_id: str, email: str | None = None) -> None:
        self.id = user_id
        self.email = email


@lru_cache(maxsize=4)
def jwks_client(url: str, lifespan: int) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(url, cache_keys=True, lifespan=lifespan, timeout=5)


def _unauthorised(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail, headers={"WWW-Authenticate": "Bearer"})


def verify_token(token: str, settings: Settings) -> dict:
    """Return the token's claims, or raise HTTPException(401)."""
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise _unauthorised("Malformed access token") from exc
    alg = header.get("alg")
    options = {"require": REQUIRED_CLAIMS}
    try:
        if settings.supabase_url and alg in ASYMMETRIC_ALGORITHMS:
            key = jwks_client(settings.jwks_url, settings.jwks_cache_seconds).get_signing_key_from_jwt(token).key
            return jwt.decode(
                token,
                key,
                algorithms=ASYMMETRIC_ALGORITHMS,
                audience=settings.supabase_jwt_audience,
                issuer=settings.jwt_issuer,
                options=options,
                leeway=LEEWAY_SECONDS,
            )
        if settings.supabase_jwt_secret and alg in LEGACY_ALGORITHMS:
            return jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=LEGACY_ALGORITHMS,
                audience=settings.supabase_jwt_audience,
                issuer=settings.jwt_issuer,  # checked too when the project URL is known
                options=options,
                leeway=LEEWAY_SECONDS,
            )
    except jwt.PyJWKClientConnectionError as exc:
        log.error("could not fetch signing keys: %s", exc)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Cannot verify sign-in right now") from exc
    except jwt.PyJWTError as exc:
        raise _unauthorised("Invalid or expired access token") from exc
    raise _unauthorised("Access token is signed in a way this server does not accept")


LOOPBACK = {"127.0.0.1", "::1", "localhost", "testclient"}
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "testserver"}


def _from_this_computer(request: Request) -> bool:
    """True only when the caller and the address used are both this computer.

    Checking the Host header as well stops a reverse proxy on the same machine (whose requests
    also come from 127.0.0.1) from passing outside visitors through as local.
    """
    client = request.client.host if request.client else ""
    host = (request.url.hostname or "").lower()  # from the Host header
    return client in LOOPBACK and host in LOCAL_HOSTS


def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    settings: Settings = Depends(get_settings),
) -> CurrentUser:
    if not settings.auth_configured:
        # Fail closed: without sign-in settings, only an explicit local mode on this computer gets in.
        if settings.is_production or not settings.local_mode or not _from_this_computer(request):
            log.error("sign-in is not configured and local mode does not apply to this request")
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Sign-in is not set up on this server")
        user = CurrentUser(settings.dev_user_id, "dev@localhost")
    else:
        if creds is None or creds.scheme.lower() != "bearer":
            raise _unauthorised("Missing access token")
        claims = verify_token(creds.credentials, settings)
        sub = claims.get("sub")
        if not sub or claims.get("role") == "anon":
            raise _unauthorised("Token does not belong to a signed-in user")
        user = CurrentUser(str(sub), claims.get("email"))
    request.state.user_id = user.id  # used by the rate limiter and request logs
    return user
