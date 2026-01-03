"""add_level_up_profile_fields

Revision ID: add_level_up_profile_fields
Revises: 20260105_scheduled_tasks
Create Date: 2026-01-06 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '20260106_add_level_up_profile_fields'
down_revision: Union[str, None] = '20260105_scheduled_tasks'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Добавляем поля для Level Up в user_profiles
    op.add_column('user_profiles', sa.Column('terms_accepted_at', sa.DateTime(), nullable=True))
    op.add_column('user_profiles', sa.Column('onboarding_completed_at', sa.DateTime(), nullable=True))
    op.add_column('user_profiles', sa.Column('subscription_level', sa.String(length=20), server_default='free', nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('user_profiles', 'subscription_level')
    op.drop_column('user_profiles', 'onboarding_completed_at')
    op.drop_column('user_profiles', 'terms_accepted_at')

