from __future__ import annotations

import time
import uuid

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from sqlalchemy import text

from app.api import auth, billing, campaigns, ops, pipedrive_webhook, send, tracking
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.idempotency import IdempotencyMiddleware
from app.core.logging import configure_logging, get_logger
from app.core.rate_limit import limiter, rate_limit_exceeded_handler
from app.core.redis_client import get_redis
from worker.celery_app import celery_app

configure_logging()
logger = get_logger("pipemerge.api")

app = FastAPI(title=settings.app_name)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)

app.add_middleware(SlowAPIMiddleware)
app.add_middleware(
    IdempotencyMiddleware,
    redis_client=get_redis(),
    tracked_prefixes=(f"{settings.api_prefix}/campaigns",),
    ttl_seconds=86400,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    """Attach request-id and emit structured request/response logs."""
    request_id = str(uuid.uuid4())
    request.state.request_id = request_id

    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(
        request_id=request_id,
        endpoint=request.url.path,
    )

    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:  # noqa: BLE001
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        logger.error(
            "request_failed",
            request_id=request_id,
            method=request.method,
            path=request.url.path,
            duration_ms=duration_ms,
            user_id=getattr(request.state, "user_id", None),
            error=str(exc),
        )
        raise

    duration_ms = round((time.perf_counter() - started) * 1000, 2)
    logger.info(
        "request_completed",
        request_id=request_id,
        method=request.method,
        path=request.url.path,
        status_code=response.status_code,
        duration_ms=duration_ms,
        user_id=getattr(request.state, "user_id", None),
    )
    response.headers["X-Request-Id"] = request_id
    return response


@app.get("/health")
def health() -> JSONResponse:
    """Run DB, Redis, and Celery checks for operational readiness."""
    db_ok = False
    redis_ok = False
    celery_ok = False

    try:
        db = SessionLocal()
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:  # noqa: BLE001
        db_ok = False
    finally:
        try:
            db.close()
        except Exception:  # noqa: BLE001
            pass

    try:
        redis_ok = bool(get_redis().ping())
    except Exception:  # noqa: BLE001
        redis_ok = False

    try:
        ping_response = celery_app.control.inspect(timeout=1.0).ping()
        celery_ok = bool(ping_response)
    except Exception:  # noqa: BLE001
        celery_ok = False

    status_code = 200 if db_ok and redis_ok and celery_ok else 503
    return JSONResponse(
        status_code=status_code,
        content={
            "ok": status_code == 200,
            "service": settings.app_name,
            "checks": {
                "database": db_ok,
                "redis": redis_ok,
                "celery": celery_ok,
            },
        },
    )


app.include_router(auth.router, prefix=settings.api_prefix)
app.include_router(campaigns.router, prefix=settings.api_prefix)
app.include_router(send.router, prefix=settings.api_prefix)
app.include_router(tracking.router, prefix=settings.api_prefix)
app.include_router(billing.router, prefix=settings.api_prefix)
app.include_router(pipedrive_webhook.router, prefix=settings.api_prefix)
app.include_router(ops.router, prefix=settings.api_prefix)
