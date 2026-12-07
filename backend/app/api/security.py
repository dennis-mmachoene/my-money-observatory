"""HTTP hardening: security headers, request ids and per-user rate limits.

Security headers. The API only serves JSON, so its pages may not be framed,
sniffed, cached or used to load scripts. HSTS (always use HTTPS) is sent in
production only, because local development runs on plain http.

Rate limits. A sliding window per user and per bucket, kept in memory. That is
right for a single API process, which is how this app is deployed for one
person. Running several processes behind a load balancer would need a shared
store (for example Redis) instead; see docs/SECURITY.md.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from collections import defaultdict, deque
from collections.abc import Callable

from fastapi import Depends, HTTPException, status
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.auth import CurrentUser, get_current_user
from app.config import Settings, get_settings

log = logging.getLogger("app.access")

BASE_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-site",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
    "Cache-Control": "no-store",
}
# The interactive API docs page loads its own scripts and styles, so it gets a looser policy.
DOCS_PATHS = ("/docs", "/redoc", "/openapi.json")
DOCS_CSP = (
    "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; img-src 'self' data: https://fastapi.tiangolo.com; "
    "frame-ancestors 'none'"
)
HSTS = "max-age=63072000; includeSubDomains"


class SecurityMiddleware:
    """Adds security headers and a request id, and writes one log line per request.

    The log line has method, path, status, time and user id, never the query
    string or body, which could contain financial details.
    """

    def __init__(self, app: ASGIApp, production: bool = False) -> None:
        self.app = app
        self.production = production

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = uuid.uuid4().hex[:16]
        scope.setdefault("state", {})["request_id"] = request_id
        path = scope.get("path", "")
        started = time.perf_counter()
        status_code = 500

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = [(k, v) for k, v in message.get("headers", []) if k.lower() != b"server"]
                present = {k.lower() for k, _ in headers}
                extra = dict(BASE_HEADERS)
                if path.startswith(DOCS_PATHS):
                    extra["Content-Security-Policy"] = DOCS_CSP
                if self.production:
                    extra["Strict-Transport-Security"] = HSTS
                extra["X-Request-ID"] = request_id
                for k, v in extra.items():
                    if k.lower().encode() not in present:
                        headers.append((k.lower().encode(), v.encode()))
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            user = scope.get("state", {}).get("user_id", "-")
            ms = round((time.perf_counter() - started) * 1000)
            log.info("%s %s %s %dms user=%s id=%s", scope.get("method"), path, status_code, ms, user, request_id)


class RateLimiter:
    """Sliding-window counter per (bucket, user). Thread safe."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._clock = clock

    def check(self, bucket: str, user_id: str, limit: int, window_seconds: int) -> int | None:
        """Record a hit. Returns None if allowed, or the seconds to wait if over the limit."""
        now = self._clock()
        with self._lock:
            hits = self._hits[(bucket, user_id)]
            while hits and hits[0] <= now - window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                return max(1, int(hits[0] + window_seconds - now) + 1)
            hits.append(now)
            return None

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()

BUCKETS: dict[str, tuple[str, int]] = {
    # bucket: (setting name, window in seconds)
    "requests": ("rate_limit_requests_per_minute", 60),
    "uploads": ("rate_limit_uploads_per_hour", 3600),
    "training": ("rate_limit_training_per_hour", 3600),
    "exports": ("rate_limit_exports_per_hour", 3600),
    "questions": ("rate_limit_questions_per_hour", 3600),
}


def rate_limit(bucket: str) -> Callable:
    """FastAPI dependency: limit how often one user can call a group of endpoints."""
    setting, window = BUCKETS[bucket]

    def dependency(user: CurrentUser = Depends(get_current_user), settings: Settings = Depends(get_settings)) -> None:
        wait = limiter.check(bucket, user.id, getattr(settings, setting), window)
        if wait is not None:
            log.warning("rate limit bucket=%s user=%s", bucket, user.id)
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                f"Too many requests. Try again in {wait} seconds.",
                headers={"Retry-After": str(wait)},
            )

    dependency.__name__ = f"rate_limit_{bucket}"
    return dependency
