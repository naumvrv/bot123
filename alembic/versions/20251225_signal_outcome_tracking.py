"""Add outcome tracking fields to signals table

Revision ID: 20251225_signal_outcome
Revises: 20251225_update_defaults
Create Date: 2025-12-25 21:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '20251225_signal_outcome'
down_revision: Union[str, None] = '20251225_update_defaults'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Добавить поля для отслеживания исходов сигналов."""
    op.add_column('signals', sa.Column('outcome', sa.String(length=20), nullable=True))
    op.add_column('signals', sa.Column('actual_pnl_pct', sa.Float(), nullable=True))
    op.add_column('signals', sa.Column('exit_price', sa.Numeric(precision=24, scale=8), nullable=True))
    op.add_column('signals', sa.Column('exit_time', sa.DateTime(), nullable=True))
    
    # Добавляем индекс для быстрого поиска сигналов без outcome
    op.create_index('ix_signals_outcome_null', 'signals', ['outcome'], postgresql_where=sa.text('outcome IS NULL'))


def downgrade() -> None:
    """Удалить поля outcome tracking."""
    op.drop_index('ix_signals_outcome_null', table_name='signals')
    op.drop_column('signals', 'exit_time')
    op.drop_column('signals', 'exit_price')
    op.drop_column('signals', 'actual_pnl_pct')
    op.drop_column('signals', 'outcome')







