"""Add notification_subscriptions and notifications tables

Revision ID: 20260104_notification_system
Revises: 20260103_watchlist
Create Date: 2026-01-04 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '20260104_notification_system'
down_revision: Union[str, None] = '20260103_watchlist'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Создать таблицы notification_subscriptions и notifications."""
    
    # Создать таблицу notification_subscriptions
    op.create_table(
        'notification_subscriptions',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('event_type', sa.String(length=50), nullable=False),
        sa.Column('channel', sa.String(length=20), nullable=False),
        sa.Column('is_enabled', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('rate_limit_per_minute', sa.Integer(), nullable=True),
        sa.Column('preferences', postgresql.JSON(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'event_type', 'channel', name='uq_notification_subscription')
    )
    op.create_index('ix_notification_subscriptions_user_id', 'notification_subscriptions', ['user_id'])
    op.create_index(
        'ix_notification_subscriptions_active',
        'notification_subscriptions',
        ['user_id', 'event_type', 'is_enabled']
    )
    
    # Создать таблицу notifications
    op.create_table(
        'notifications',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('subscription_id', sa.Integer(), nullable=False),
        sa.Column('channel', sa.String(length=20), nullable=False),
        sa.Column('message_template', sa.String(length=100), nullable=False),
        sa.Column('template_vars', postgresql.JSON(astext_type=sa.Text()), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False, server_default='pending'),
        sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('next_retry_at', sa.DateTime(), nullable=True),
        sa.Column('delivered_at', sa.DateTime(), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['subscription_id'], ['notification_subscriptions.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(
        'ix_notifications_status_retry',
        'notifications',
        ['status', 'next_retry_at']
    )
    op.create_index('ix_notifications_subscription_id', 'notifications', ['subscription_id'])
    op.create_index('ix_notifications_created_at', 'notifications', ['created_at'])


def downgrade() -> None:
    """Удалить таблицы notifications и notification_subscriptions."""
    op.drop_index('ix_notifications_created_at', table_name='notifications')
    op.drop_index('ix_notifications_subscription_id', table_name='notifications')
    op.drop_index('ix_notifications_status_retry', table_name='notifications')
    op.drop_table('notifications')
    op.drop_index('ix_notification_subscriptions_active', table_name='notification_subscriptions')
    op.drop_index('ix_notification_subscriptions_user_id', table_name='notification_subscriptions')
    op.drop_table('notification_subscriptions')


