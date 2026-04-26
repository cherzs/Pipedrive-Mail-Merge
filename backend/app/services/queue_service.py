from __future__ import annotations

import random
from datetime import UTC, datetime
from typing import Any, Literal

from redis import Redis
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.redis_client import get_redis
from app.models.campaign import Campaign
from app.models.email_log import EmailLog
from worker.celery_app import celery_app


def _campaign_stats_key(campaign_id: str) -> str:
    """Build Redis hash key used for campaign counters."""
    return f"campaign:stats:{campaign_id}"


def init_campaign_stats_cache(redis_client: Redis, campaign: Campaign) -> None:
    """Initialize Redis hash so counter updates are atomic across workers."""
    key = _campaign_stats_key(str(campaign.id))
    redis_client.hset(
        key,
        mapping={
            "sent_count": int(campaign.sent_count or 0),
            "open_count": int(campaign.open_count or 0),
            "click_count": int(campaign.click_count or 0),
            "failed_count": int(campaign.failed_count or 0),
            "total_recipients": int(campaign.total_recipients or 0),
        },
    )
    redis_client.expire(key, 86400)


CadenceProfile = Literal["safe", "balanced", "fast"]


def _cadence_bounds(profile: CadenceProfile) -> tuple[int, int]:
    """Return delay bounds (seconds) for each delivery profile."""
    if profile == "safe":
        return (20, 45)
    if profile == "fast":
        return (2, 5)
    return (8, 18)


def enqueue_campaign(db: Session, campaign: Campaign, profile: CadenceProfile = "balanced") -> dict[str, Any]:
    """Queue pending email logs with profile-based randomized delay."""
    pending_logs = db.scalars(
        select(EmailLog)
        .where(EmailLog.campaign_id == campaign.id)
        .where(EmailLog.status.in_(["pending", "retrying"]))
    ).all()

    redis_client = get_redis()
    init_campaign_stats_cache(redis_client, campaign)

    cumulative_delay = 0
    queued = 0
    min_delay, max_delay = _cadence_bounds(profile)
    for log in pending_logs:
        delay = random.randint(min_delay, max_delay)
        cumulative_delay += delay
        celery_app.send_task(
            "worker.tasks.send_campaign_email",
            args=[str(campaign.id), str(log.id)],
            countdown=cumulative_delay,
        )
        queued += 1

    campaign.status = "sending"
    campaign.started_at = datetime.now(UTC).replace(tzinfo=None)
    db.add(campaign)
    db.commit()

    return {"queued": queued, "profile": profile, "delay_range_seconds": [min_delay, max_delay]}


def queue_campaign_stats_update(campaign_id: str, sent: int = 0, opened: int = 0, clicked: int = 0, failed: int = 0) -> None:
    """Queue asynchronous campaign aggregate update task."""
    celery_app.send_task(
        "worker.tasks.update_campaign_stats",
        args=[campaign_id, sent, opened, clicked, failed],
    )
