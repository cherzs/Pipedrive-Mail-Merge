"""add pipedrive profile fields

Revision ID: 004
Revises: 003
Create Date: 2026-04-26 09:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '004'
down_revision: Union[str, None] = '003_replace_stripe_lemon'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('users', sa.Column('pipedrive_name', sa.String(length=255), nullable=True))
    op.add_column('users', sa.Column('pipedrive_email', sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column('users', 'pipedrive_email')
    op.drop_column('users', 'pipedrive_name')
