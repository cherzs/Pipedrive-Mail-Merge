"""Replace Stripe billing columns with Lemon Squeezy columns.

Revision ID: 003_replace_stripe_lemon
Revises: 002_auth_refresh_tokens
Create Date: 2026-04-26
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "003_replace_stripe_lemon"
down_revision = "002_auth_refresh_tokens"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Drop Stripe fields and add Lemon Squeezy billing fields."""
    op.drop_column("users", "stripe_customer_id")
    op.drop_column("users", "stripe_subscription_id")

    op.add_column("users", sa.Column("lemon_subscription_id", sa.String(length=255), nullable=True))
    op.add_column("users", sa.Column("lemon_variant_id", sa.String(length=255), nullable=True))
    op.add_column(
        "users",
        sa.Column("billing_status", sa.String(length=50), nullable=False, server_default=sa.text("'inactive'")),
    )
    op.add_column("users", sa.Column("renews_at", sa.TIMESTAMP(timezone=False), nullable=True))


def downgrade() -> None:
    """Restore Stripe fields and remove Lemon Squeezy billing fields."""
    op.drop_column("users", "renews_at")
    op.drop_column("users", "billing_status")
    op.drop_column("users", "lemon_variant_id")
    op.drop_column("users", "lemon_subscription_id")

    op.add_column("users", sa.Column("stripe_subscription_id", sa.String(length=255), nullable=True))
    op.add_column("users", sa.Column("stripe_customer_id", sa.String(length=255), nullable=True))
