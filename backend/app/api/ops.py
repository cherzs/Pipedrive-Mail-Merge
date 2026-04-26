from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import func, select

from app.core.auth_middleware import DbSession
from app.core.redis_client import get_redis
from app.models.campaign import Campaign
from app.models.email_log import EmailLog

router = APIRouter(prefix="/ops", tags=["ops"])


@router.get("/summary")
def ops_summary(db: DbSession) -> dict:
    """Return lightweight operational counters for triage dashboards."""
    redis_ok = False
    queue_depth = 0
    try:
        redis_client = get_redis()
        redis_ok = bool(redis_client.ping())
        queue_depth = int(redis_client.llen("celery") or 0)
    except Exception:  # noqa: BLE001
        redis_ok = False
        queue_depth = 0

    active_campaigns = int(db.scalar(select(func.count(Campaign.id)).where(Campaign.status == "sending")) or 0)
    failed_campaigns = int(db.scalar(select(func.count(Campaign.id)).where(Campaign.status == "failed")) or 0)
    failed_emails_24h = int(
        db.scalar(
            select(func.count(EmailLog.id))
            .where(EmailLog.status == "failed")
            .where(EmailLog.error_message.is_not(None))
        )
        or 0
    )

    return {
        "redis_ok": redis_ok,
        "celery_queue_depth": queue_depth,
        "active_campaigns": active_campaigns,
        "failed_campaigns": failed_campaigns,
        "failed_emails_total": failed_emails_24h,
    }
