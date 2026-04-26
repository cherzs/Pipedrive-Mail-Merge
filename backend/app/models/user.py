from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.campaign import Campaign


class User(Base):
    """Represents a Pipedrive account user installed in PipeMerge."""

    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("pipedrive_user_id", name="uq_users_pipedrive_user_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    pipedrive_user_id: Mapped[str] = mapped_column(String(255), nullable=False)
    pipedrive_company_id: Mapped[str | None] = mapped_column(String(255))

    pipedrive_access_token: Mapped[str | None] = mapped_column(Text)
    pipedrive_refresh_token: Mapped[str | None] = mapped_column(Text)

    gmail_token_encrypted: Mapped[str | None] = mapped_column(Text)
    gmail_email: Mapped[str | None] = mapped_column(String(255))

    plan: Mapped[str] = mapped_column(String(50), default="lite", server_default="lite")
    daily_quota_used: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    quota_reset_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), server_default=func.now())

    lemon_subscription_id: Mapped[str | None] = mapped_column(String(255))
    lemon_variant_id: Mapped[str | None] = mapped_column(String(255))
    billing_status: Mapped[str] = mapped_column(String(50), default="inactive", server_default="inactive")
    renews_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), server_default=func.now(), onupdate=func.now())

    campaigns: Mapped[list["Campaign"]] = relationship(back_populates="user", cascade="all, delete-orphan")
