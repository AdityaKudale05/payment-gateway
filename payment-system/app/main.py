"""FastAPI application entrypoint.

Wires together: structured logging, a per-request correlation id, CORS for the
React frontend, centralized domain-error handling, and all routers.

Run locally with:  uvicorn app.main:app --reload
"""
from __future__ import annotations

import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.errors import (
    ConflictError,
    DomainError,
    NotFoundError,
    PaymentProviderError,
    ValidationError,
)
from app.logging_config import configure_logging, get_logger, request_id_ctx

settings = get_settings()
configure_logging(settings.log_level)
logger = get_logger("app")

app = FastAPI(
    title="Payments API",
    version="1.0.0",
    description="Multi-merchant Stripe Connect payments: checkout, refunds, subscriptions.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_request_id(request: Request, call_next):
    """Attach a correlation id to every request and echo it back."""
    request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
    token = request_id_ctx.set(request_id)
    try:
        response = await call_next(request)
    finally:
        request_id_ctx.reset(token)
    response.headers["X-Request-ID"] = request_id
    return response


# --------------------------------------------------------------------------
# Centralized error handling: map domain errors to HTTP status codes so each
# route/service can raise semantic exceptions without knowing about HTTP.
# --------------------------------------------------------------------------
def _error_body(message: str) -> dict[str, object]:
    return {"error": message, "request_id": request_id_ctx.get()}


@app.exception_handler(NotFoundError)
async def _handle_not_found(request: Request, exc: NotFoundError):
    return JSONResponse(status_code=404, content=_error_body(str(exc)))


@app.exception_handler(ConflictError)
async def _handle_conflict(request: Request, exc: ConflictError):
    return JSONResponse(status_code=409, content=_error_body(str(exc)))


@app.exception_handler(ValidationError)
async def _handle_validation(request: Request, exc: ValidationError):
    return JSONResponse(status_code=422, content=_error_body(str(exc)))


@app.exception_handler(PaymentProviderError)
async def _handle_provider(request: Request, exc: PaymentProviderError):
    # 502: an upstream dependency (Stripe) failed the operation.
    return JSONResponse(status_code=502, content=_error_body(str(exc)))


@app.exception_handler(DomainError)
async def _handle_domain(request: Request, exc: DomainError):
    return JSONResponse(status_code=400, content=_error_body(str(exc)))


@app.exception_handler(Exception)
async def _handle_unexpected(request: Request, exc: Exception):
    # Never leak internals; log the full trace with the correlation id.
    logger.exception("unhandled error", extra={"extra": {"path": request.url.path}})
    return JSONResponse(status_code=500, content=_error_body("internal server error"))


# --------------------------------------------------------------------------
# Routers
# --------------------------------------------------------------------------
from app.routes import (  # noqa: E402  (import after app is configured)
    checkout,
    health,
    merchants,
    orders,
    products,
    refunds,
    subscriptions,
    webhooks,
)

app.include_router(health.router)
app.include_router(merchants.router)
app.include_router(products.router)
app.include_router(checkout.router)
app.include_router(orders.router)
app.include_router(refunds.router)
app.include_router(subscriptions.router)
app.include_router(webhooks.router)


@app.get("/", tags=["health"])
def root() -> dict[str, str]:
    return {"service": "payments-api", "status": "ok"}
