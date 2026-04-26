"""Backward-compatible dependency exports.

New code should import from ``app.core.auth_middleware`` directly.
"""

from app.core.auth_middleware import CurrentUser, DbSession, get_current_user

__all__ = ["DbSession", "CurrentUser", "get_current_user"]
