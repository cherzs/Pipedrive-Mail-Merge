from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from celery import Task
from redis import Redis
from sqlalchemy import update

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.logging import configure_logging, get_logger
from app.core.redis_client import get_redis
from app.models.campaign import Campaign
from app.models.email_log import EmailLog
from app.models.user import User
from app.services.gmail_service import (
    GmailAuthError,
    GmailInvalidRecipientError,
    GmailNonRecoverableError,
    GmailQuotaError,
    GmailRecoverableError,
    send_email,
)
from app.services.queue_service import queue_campaign_stats_update
from app.services.billing_service import increment_quota_used
from app.services.template_engine import build_tracked_html
from worker.celery_app import celery_app

MAX_RETRY_ATTEMPTS = 3

configure_logging()
logger = get_logger("pipemerge.worker")


def _campaign_stats_key(campaign_id: str) -> str:
    """Return Redis key used for campaign aggregate counters."""
    return f"campaign:stats:{campaign_id}"


def _mark_failed(db, log: EmailLog, reason: str) -> None:
    """Mark a log row as failed and persist error details."""
    log.status = "failed"
    log.error_message = reason
    db.add(log)
    db.commit()


@celery_app.task(name="worker.tasks.send_campaign_email", bind=True, max_retries=MAX_RETRY_ATTEMPTS)
def send_campaign_email(self: Task, campaign_id: str, email_log_id: str) -> dict[str, str]:
    """Send one campaign email with selective retry policy and exponential backoff."""
    db = SessionLocal()
    try:
        campaign = db.get(Campaign, UUID(campaign_id))
        log = db.get(EmailLog, UUID(email_log_id))

        if not campaign or not log:
            logger.warning("send_skipped_missing_records", campaign_id=campaign_id, email_log_id=email_log_id)
            return {"status": "skipped", "reason": "campaign_or_log_missing"}

        if log.status == "sent":
            logger.info("send_skipped_already_sent", campaign_id=campaign_id, email_log_id=email_log_id)
            return {"status": "skipped", "reason": "already_sent"}

        user = db.get(User, campaign.user_id)
        if not user:
            _mark_failed(db, log, "User not found")
            queue_campaign_stats_update(campaign_id, failed=1)
            logger.error("send_failed_user_missing", campaign_id=campaign_id, email_log_id=email_log_id)
            return {"status": "failed", "reason": "user_not_found"}

        subject = log.personalized_subject or campaign.subject
        body_html = log.personalized_body_html or campaign.body_html
        tracked_html = build_tracked_html(body_html, base_url=settings.app_base_url, token=str(log.id))

        message_id = send_email(
            db=db,
            user=user,
            recipient_email=log.recipient_email,
            subject=subject,
            html_body=tracked_html,
        )

        log.status = "sent"
        log.gmail_message_id = message_id
        log.error_message = None
        log.sent_at = datetime.now(UTC).replace(tzinfo=None)
        db.add(log)
        db.commit()

        increment_quota_used(db, str(user.id), amount=1)
        queue_campaign_stats_update(campaign_id, sent=1)

        logger.info(
            "email_sent",
            campaign_id=campaign_id,
            email_log_id=email_log_id,
            recipient_email=log.recipient_email,
            gmail_message_id=message_id,
        )
        return {"status": "sent", "email_log_id": email_log_id}

    except (ConnectionError, TimeoutError, GmailRecoverableError) as exc:
        campaign = db.get(Campaign, UUID(campaign_id))
        log = db.get(EmailLog, UUID(email_log_id))
        if not log:
            logger.error("retry_failed_log_missing", campaign_id=campaign_id, email_log_id=email_log_id)
            return {"status": "failed", "reason": "log_missing_on_retry"}

        retry_attempt = int(self.request.retries) + 1
        log.retry_count = retry_attempt
        log.error_message = str(exc)

        if retry_attempt > MAX_RETRY_ATTEMPTS:
            log.status = "failed"
            db.add(log)
            db.commit()
            if campaign:
                queue_campaign_stats_update(campaign_id, failed=1)
            logger.error(
                "email_failed_max_retries",
                campaign_id=campaign_id,
                email_log_id=email_log_id,
                retries=retry_attempt,
                error=str(exc),
            )
            return {"status": "failed", "reason": "max_retries_exceeded"}

        log.status = "retrying"
        db.add(log)
        db.commit()

        countdown = 30 * (2 ** (retry_attempt - 1))
        logger.warning(
            "email_retry_scheduled",
            campaign_id=campaign_id,
            email_log_id=email_log_id,
            retry_attempt=retry_attempt,
            countdown_seconds=countdown,
            error=str(exc),
        )
        raise self.retry(exc=exc, countdown=countdown)

    except (GmailInvalidRecipientError, GmailQuotaError, GmailAuthError, GmailNonRecoverableError) as exc:
        campaign = db.get(Campaign, UUID(campaign_id))
        log = db.get(EmailLog, UUID(email_log_id))
        if not log:
            logger.error("non_retryable_failed_log_missing", campaign_id=campaign_id, email_log_id=email_log_id)
            return {"status": "failed", "reason": "log_missing"}

        _mark_failed(db, log, str(exc))
        if campaign:
            queue_campaign_stats_update(campaign_id, failed=1)
        logger.error(
            "email_failed_non_retryable",
            campaign_id=campaign_id,
            email_log_id=email_log_id,
            error=str(exc),
        )
        return {"status": "failed", "reason": "non_retryable"}

    except Exception as exc:  # noqa: BLE001
        campaign = db.get(Campaign, UUID(campaign_id))
        log = db.get(EmailLog, UUID(email_log_id))
        if log:
            _mark_failed(db, log, f"Unexpected send error: {exc}")
            if campaign:
                queue_campaign_stats_update(campaign_id, failed=1)
        logger.error(
            "email_failed_unexpected",
            campaign_id=campaign_id,
            email_log_id=email_log_id,
            error=str(exc),
        )
        return {"status": "failed", "reason": "unexpected"}

    finally:
        db.close()


@celery_app.task(name="worker.tasks.reset_daily_quota")
def reset_daily_quota() -> dict[str, int]:
    """Reset all user daily quota counters at 00:00 UTC."""
    db = SessionLocal()
    try:
        now = datetime.now(UTC).replace(tzinfo=None)
        result = db.execute(update(User).values(daily_quota_used=0, quota_reset_at=now))
        db.commit()
        updated = int(result.rowcount or 0)
        logger.info("daily_quota_reset", updated_users=updated)
        return {"updated_users": updated}
    finally:
        db.close()


@celery_app.task(name="worker.tasks.update_campaign_stats")
def update_campaign_stats(campaign_id: str, sent: int = 0, opened: int = 0, clicked: int = 0, failed: int = 0) -> dict[str, int | str]:
    """Atomically update campaign counters using Redis-backed increments."""
    redis_client: Redis = get_redis()
    db = SessionLocal()
    try:
        key = _campaign_stats_key(campaign_id)

        if sent:
            redis_client.hincrby(key, "sent_count", int(sent))
        if opened:
            redis_client.hincrby(key, "open_count", int(opened))
        if clicked:
            redis_client.hincrby(key, "click_count", int(clicked))
        if failed:
            redis_client.hincrby(key, "failed_count", int(failed))
        redis_client.expire(key, 86400)

        stats = redis_client.hgetall(key)

        campaign = db.get(Campaign, UUID(campaign_id))
        if not campaign:
            logger.warning("campaign_stats_update_skipped", campaign_id=campaign_id)
            return {"status": "campaign_not_found"}

        campaign.sent_count = int(stats.get("sent_count", campaign.sent_count))
        campaign.open_count = int(stats.get("open_count", campaign.open_count))
        campaign.click_count = int(stats.get("click_count", campaign.click_count))
        campaign.failed_count = int(stats.get("failed_count", campaign.failed_count))

        if campaign.total_recipients > 0 and (campaign.sent_count + campaign.failed_count) >= campaign.total_recipients:
            campaign.status = "completed"
            campaign.completed_at = datetime.now(UTC).replace(tzinfo=None)
            logger.info("campaign_completed", campaign_id=campaign_id)

        db.add(campaign)
        db.commit()

        return {
            "status": "ok",
            "sent_count": campaign.sent_count,
            "open_count": campaign.open_count,
            "click_count": campaign.click_count,
            "failed_count": campaign.failed_count,
        }
    finally:
        db.close()
