"""Add scheduled_tasks table

Revision ID: 20260105_scheduled_tasks
Revises: 20260104_notification_system
Create Date: 2026-01-05 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '20260105_scheduled_tasks'
down_revision: Union[str, None] = '20260104_notification_system'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Создать таблицу scheduled_tasks."""
    
    op.create_table(
        'scheduled_tasks',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('interval_seconds', sa.Integer(), nullable=False),
        sa.Column('priority', sa.Integer(), nullable=False, server_default='3'),
        sa.Column('last_run_at', sa.DateTime(), nullable=True),
        sa.Column('next_run_at', sa.DateTime(), nullable=False),
        sa.Column('run_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('error_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('enabled', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('config', postgresql.JSON(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name', name='uq_scheduled_task_name')
    )
    op.create_index('ix_scheduled_tasks_name', 'scheduled_tasks', ['name'])
    op.create_index('ix_scheduled_tasks_next_run_at', 'scheduled_tasks', ['next_run_at'])
    op.create_index('ix_scheduled_tasks_enabled', 'scheduled_tasks', ['enabled'])


def downgrade() -> None:
    """Удалить таблицу scheduled_tasks."""
    op.drop_index('ix_scheduled_tasks_enabled', table_name='scheduled_tasks')
    op.drop_index('ix_scheduled_tasks_next_run_at', table_name='scheduled_tasks')
    op.drop_index('ix_scheduled_tasks_name', table_name='scheduled_tasks')
    op.drop_table('scheduled_tasks')


