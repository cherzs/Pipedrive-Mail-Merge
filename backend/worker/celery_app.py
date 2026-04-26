from __future__ import annotations

from celery import Celery
from celery.schedules import crontab

from app.core.config import settings

celery_app = Celery(
    "pipemerge",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["worker.tasks"]
)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    beat_schedule={
        "reset-daily-quota-utc-midnight": {
            "task": "worker.tasks.reset_daily_quota",
            "schedule": crontab(hour=0, minute=0),
        }
    },
)
