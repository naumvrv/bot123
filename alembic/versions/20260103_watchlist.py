"""Add user_watchlists table and analysis_mode to user_profiles

Revision ID: 20260103_watchlist
Revises: 20260102_user_signal_tracking
Create Date: 2026-01-03 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '20260103_watchlist'
down_revision: Union[str, None] = '20260102_user_signal_tracking'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Добавить таблицу user_watchlists и поле analysis_mode в user_profiles."""
    # Добавить поле analysis_mode в user_profiles
    op.add_column(
        'user_profiles',
        sa.Column('analysis_mode', sa.String(length=20), nullable=False, server_default='market_scan')
    )
    
    # Создать таблицу user_watchlists
    op.create_table(
        'user_watchlists',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('symbols', postgresql.JSON(astext_type=sa.Text()), nullable=False, server_default='[]'),
        sa.Column('timeframes', postgresql.JSON(astext_type=sa.Text()), nullable=False, server_default='[]'),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', name='uq_user_watchlist_user_id')
    )
    op.create_index('ix_user_watchlists_user_id', 'user_watchlists', ['user_id'])
    op.create_index('ix_user_watchlists_active', 'user_watchlists', ['is_active'])


def downgrade() -> None:
    """Удалить таблицу user_watchlists и поле analysis_mode из user_profiles."""
    op.drop_index('ix_user_watchlists_active', table_name='user_watchlists')
    op.drop_index('ix_user_watchlists_user_id', table_name='user_watchlists')
    op.drop_table('user_watchlists')
    op.drop_column('user_profiles', 'analysis_mode')



