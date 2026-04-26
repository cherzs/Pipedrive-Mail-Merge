from __future__ import annotations

import base64
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Query, Request
from fastapi.responses import RedirectResponse, Response
from sqlalchemy import select

from app.core.auth_middleware import DbSession
from app.core.rate_limit import limiter, ip_rate_limit_key
from app.models.email_log import EmailLog
from app.models.tracking import TrackingEvent
from app.services.queue_service import queue_campaign_stats_update

router = APIRouter(prefix="/track", tags=["tracking"])

PIXEL_BYTES = bytes(
    [
        137,
        80,
        78,
        71,
        13,
        10,
        26,
        10,
        0,
        0,
        0,
        13,
        73,
        72,
        68,
        82,
        0,
        0,
        0,
        1,
        0,
        0,
        0,
        1,
        8,
        6,
        0,
        0,
        0,
        31,
        21,
        196,
        137,
        0,
        0,
        0,
        10,
        73,
        68,
        65,
        84,
        120,
        156,
        99,
        248,
        15,
        0,
        1,
        1,
        1,
        0,
        24,
        221,
        141,
        149,
        0,
        0,
        0,
        0,
        73,
        69,
        78,
        68,
        174,
        66,
        96,
        130,
    ]
)


def _decode_url(encoded: str) -> str:
    """Decode base64url-encoded redirect URL value."""
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode(encoded + padding).decode()


def _find_log(db: DbSession, token: str) -> EmailLog | None:
    """Resolve tracking token into EmailLog UUID record."""
    try:
        token_uuid = UUID(token)
    except ValueError:
        return None
    return db.scalar(select(EmailLog).where(EmailLog.id == token_uuid))


def _create_tracking_event(db: DbSession, log: EmailLog, event_type: str, request: Request, url_clicked: str | None = None) -> None:
    """Insert tracking event row and update first-open/click timestamps."""
    now = datetime.now(UTC).replace(tzinfo=None)

    event = TrackingEvent(
        email_log_id=log.id,
        event_type=event_type,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        url_clicked=url_clicked,
        created_at=now,
    )
    db.add(event)

    if event_type == "open" and log.opened_at is None:
        log.opened_at = now
        db.add(log)
        queue_campaign_stats_update(str(log.campaign_id), opened=1)

    if event_type == "click" and log.clicked_at is None:
        log.clicked_at = now
        db.add(log)
        queue_campaign_stats_update(str(log.campaign_id), clicked=1)

    db.commit()


@router.get("/open/{token}.png")
@limiter.limit("200/minute", key_func=ip_rate_limit_key)
def open_pixel(token: str, request: Request, db: DbSession) -> Response:
    """Track open event and return 1x1 transparent PNG."""
    log = _find_log(db, token)
    if log:
        _create_tracking_event(db, log, "open", request)
    return Response(content=PIXEL_BYTES, media_type="image/png")


@router.get("/click/{token}")
@limiter.limit("200/minute", key_func=ip_rate_limit_key)
def click_redirect(token: str, request: Request, db: DbSession, u: str = Query(...)) -> RedirectResponse:
    """Track click event and redirect to original target URL."""
    try:
        target_url = _decode_url(u)
    except Exception:  # noqa: BLE001
        target_url = "https://www.google.com"

    log = _find_log(db, token)
    if log:
        _create_tracking_event(db, log, "click", request, url_clicked=target_url)

    return RedirectResponse(url=target_url, status_code=307)
