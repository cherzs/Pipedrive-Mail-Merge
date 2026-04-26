from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.user import User

PLAN_QUOTAS = {
    "lite": 20,
    "power": 500,
    "enterprise": -1,
}


def get_daily_quota(plan: str) -> int:
    """Resolve plan-specific daily send quota."""
    return PLAN_QUOTAS.get(plan.lower(), PLAN_QUOTAS["lite"])


def ensure_quota_reset(db: Session, user: User) -> User:
    """Reset quota counter when quota_reset_at reaches a new day."""
    now = datetime.now(UTC).replace(tzinfo=None)
    if user.quota_reset_at.date() != now.date():
        user.daily_quota_used = 0
        user.quota_reset_at = now
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


def remaining_quota(db: Session, user: User) -> int:
    """Calculate remaining daily quota for a user after reset checks."""
    fresh_user = ensure_quota_reset(db, user)
    quota = get_daily_quota(fresh_user.plan)
    if quota < 0:
        return -1
    return max(quota - fresh_user.daily_quota_used, 0)


def check_quota(db: Session, user: User, requested: int) -> tuple[bool, int]:
    """Check if `requested` sends fit within remaining daily quota."""
    remaining = remaining_quota(db, user)
    if remaining < 0:
        return True, remaining
    return requested <= remaining, remaining


def increment_quota_used(db: Session, user_id: str, amount: int = 1) -> None:
    """Increase consumed daily quota for a user."""
    try:
        user_pk = UUID(user_id)
    except ValueError:
        return

    user = db.get(User, user_pk)
    if not user:
        return

    ensure_quota_reset(db, user)
    user.daily_quota_used += max(amount, 0)
    db.add(user)
    db.commit()
