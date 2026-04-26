"""Create initial PipeMerge schema.

Revision ID: 001_initial_schema
Revises: None
Create Date: 2026-04-25
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create core users, campaigns, email_logs, and tracking_events tables."""
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("pipedrive_user_id", sa.String(length=255), nullable=False, unique=True),
        sa.Column("pipedrive_company_id", sa.String(length=255), nullable=True),
        sa.Column("pipedrive_access_token", sa.Text(), nullable=True),
        sa.Column("pipedrive_refresh_token", sa.Text(), nullable=True),
        sa.Column("gmail_token_encrypted", sa.Text(), nullable=True),
        sa.Column("gmail_email", sa.String(length=255), nullable=True),
        sa.Column("plan", sa.String(length=50), nullable=False, server_default=sa.text("'lite'")),
        sa.Column("daily_quota_used", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("quota_reset_at", sa.TIMESTAMP(timezone=False), nullable=False, server_default=sa.text("NOW()")),
        sa.Column("stripe_customer_id", sa.String(length=255), nullable=True),
        sa.Column("stripe_subscription_id", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=False), nullable=False, server_default=sa.text("NOW()")),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=False), nullable=False, server_default=sa.text("NOW()")),
    )

    op.create_table(
        "campaigns",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("subject", sa.String(length=500), nullable=False),
        sa.Column("body_html", sa.Text(), nullable=False),
        sa.Column("body_text", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=False, server_default=sa.text("'draft'")),
        sa.Column("total_recipients", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("sent_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("open_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("click_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("failed_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("scheduled_at", sa.TIMESTAMP(timezone=False), nullable=True),
        sa.Column("started_at", sa.TIMESTAMP(timezone=False), nullable=True),
        sa.Column("completed_at", sa.TIMESTAMP(timezone=False), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=False), nullable=False, server_default=sa.text("NOW()")),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=False), nullable=False, server_default=sa.text("NOW()")),
    )

    op.create_table(
        "email_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("campaign_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("recipient_email", sa.String(length=255), nullable=False),
        sa.Column("recipient_name", sa.String(length=255), nullable=True),
        sa.Column("pipedrive_person_id", sa.String(length=255), nullable=True),
        sa.Column("pipedrive_deal_id", sa.String(length=255), nullable=True),
        sa.Column("personalized_subject", sa.String(length=500), nullable=True),
        sa.Column("personalized_body_html", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("gmail_message_id", sa.String(length=255), nullable=True),
        sa.Column("opened_at", sa.TIMESTAMP(timezone=False), nullable=True),
        sa.Column("clicked_at", sa.TIMESTAMP(timezone=False), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("sent_at", sa.TIMESTAMP(timezone=False), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=False), nullable=False, server_default=sa.text("NOW()")),
    )

    op.create_table(
        "tracking_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("email_log_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("email_logs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("url_clicked", sa.Text(), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=False), nullable=False, server_default=sa.text("NOW()")),
    )

    op.create_index("idx_campaigns_user_id", "campaigns", ["user_id"])
    op.create_index("idx_campaigns_status", "campaigns", ["status"])
    op.create_index("idx_email_logs_campaign_id", "email_logs", ["campaign_id"])
    op.create_index("idx_email_logs_status", "email_logs", ["status"])
    op.create_index("idx_tracking_events_email_log_id", "tracking_events", ["email_log_id"])


def downgrade() -> None:
    """Drop initial schema objects."""
    op.drop_index("idx_tracking_events_email_log_id", table_name="tracking_events")
    op.drop_index("idx_email_logs_status", table_name="email_logs")
    op.drop_index("idx_email_logs_campaign_id", table_name="email_logs")
    op.drop_index("idx_campaigns_status", table_name="campaigns")
    op.drop_index("idx_campaigns_user_id", table_name="campaigns")

    op.drop_table("tracking_events")
    op.drop_table("email_logs")
    op.drop_table("campaigns")
    op.drop_table("users")
