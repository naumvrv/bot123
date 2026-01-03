"""Add user_signal_actions table

Revision ID: 20260102_user_signal_tracking
Revises: 20260102_user_profile
Create Date: 2026-01-02 13:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '20260102_user_signal_tracking'
down_revision: Union[str, None] = '20260102_user_profile'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Добавить таблицу user_signal_actions."""
    op.create_table(
        'user_signal_actions',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('signal_id', sa.Integer(), nullable=False),
        sa.Column('action', sa.String(length=20), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.ForeignKeyConstraint(['signal_id'], ['signals.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'signal_id', name='uq_user_signal_action')
    )
    op.create_index('ix_user_signal_actions_user_id', 'user_signal_actions', ['user_id'])
    op.create_index('ix_user_signal_actions_signal_id', 'user_signal_actions', ['signal_id'])


def downgrade() -> None:
    """Удалить таблицу user_signal_actions."""
    op.drop_index('ix_user_signal_actions_signal_id', table_name='user_signal_actions')
    op.drop_index('ix_user_signal_actions_user_id', table_name='user_signal_actions')
    op.drop_table('user_signal_actions')



