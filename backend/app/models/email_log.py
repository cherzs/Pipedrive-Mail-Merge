from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.campaign import Campaign
    from app.models.tracking import TrackingEvent


class EmailLog(Base):
    """Stores per-recipient send status, personalization payload, and delivery metadata."""

    __tablename__ = "email_logs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    campaign_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("campaigns.id", ondelete="CASCADE"),
        index=True,
    )

    recipient_email: Mapped[str] = mapped_column(String(255), nullable=False)
    recipient_name: Mapped[str | None] = mapped_column(String(255))
    pipedrive_person_id: Mapped[str | None] = mapped_column(String(255))
    pipedrive_deal_id: Mapped[str | None] = mapped_column(String(255))

    personalized_subject: Mapped[str | None] = mapped_column(String(500))
    personalized_body_html: Mapped[str | None] = mapped_column(Text)

    status: Mapped[str] = mapped_column(String(50), default="pending", server_default="pending", index=True)
    gmail_message_id: Mapped[str | None] = mapped_column(String(255))

    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False))
    clicked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False))
    error_message: Mapped[str | None] = mapped_column(Text)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), server_default=func.now())

    campaign: Mapped["Campaign"] = relationship(back_populates="email_logs")
    tracking_events: Mapped[list["TrackingEvent"]] = relationship(
        back_populates="email_log",
        cascade="all, delete-orphan",
    )
