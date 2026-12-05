"""FastAPI application entry point.  Run: uvicorn app.main:app --reload"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import account, analytics, imports, ml, transactions
from app.api.security import SecurityMiddleware, rate_limit
from app.config import get_settings
from app.db import init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger(__name__)


class UnsafeConfiguration(RuntimeError):
    pass


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    problems = settings.production_problems()
    if problems:
        for p in problems:
            log.error("unsafe production setting: %s", p)
        raise UnsafeConfiguration("Refusing to start: " + " ".join(problems))
    if not settings.is_production:
        init_db()  # production schema is managed by migrations (docs/DATABASE.md)
    yield


settings = get_settings()
app = FastAPI(
    title="My Money Observatory API",
    version="0.4.0",
    lifespan=lifespan,
    # No interactive docs in production: they advertise every endpoint to anyone.
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None,
    openapi_url=None if settings.is_production else "/openapi.json",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
    max_age=600,
)
# Added last so it wraps everything, including CORS responses and errors.
app.add_middleware(SecurityMiddleware, production=settings.is_production)


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    """Say which field is wrong without echoing the submitted values back."""
    errors = [{"field": ".".join(str(p) for p in e["loc"]), "problem": e["msg"]} for e in exc.errors()]
    return JSONResponse({"detail": errors}, status_code=422)


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    """Never show a stack trace or internal detail to the client; log it with the request id instead."""
    request_id = request.scope.get("state", {}).get("request_id", "-")
    log.exception("unhandled error id=%s", request_id, exc_info=exc)
    return JSONResponse(
        {"detail": "Something went wrong on our side.", "request_id": request_id},
        status_code=500,
    )


api_limits = [Depends(rate_limit("requests"))]
for module in (imports, transactions, analytics, ml, account):
    app.include_router(module.router, prefix="/api/v1", dependencies=api_limits)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}
