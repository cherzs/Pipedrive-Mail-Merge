from __future__ import annotations

import logging
import sys
from typing import Any

import structlog

from app.core.config import settings


_LOGGING_CONFIGURED = False


def configure_logging() -> None:
    """Configure stdlib and structlog processors for JSON or pretty dev output."""
    global _LOGGING_CONFIGURED
    if _LOGGING_CONFIGURED:
        return

    processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
    ]

    if settings.environment.lower() == "development":
        renderer = structlog.dev.ConsoleRenderer(colors=True)
    else:
        renderer = structlog.processors.JSONRenderer()

    structlog.configure(
        processors=[
            *processors,
            structlog.processors.format_exc_info,
            renderer,
        ],
        logger_factory=structlog.PrintLoggerFactory(file=sys.stdout),
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        cache_logger_on_first_use=True,
    )

    logging.basicConfig(level=settings.log_level.upper(), format="%(message)s", stream=sys.stdout)
    _LOGGING_CONFIGURED = True


def get_logger(name: str = "pipemerge"):
    """Return structlog logger bound with static app fields."""
    configure_logging()
    return structlog.get_logger(name)
