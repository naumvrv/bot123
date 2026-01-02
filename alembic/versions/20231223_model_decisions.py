"""add model_decisions and threshold_configs tables

Revision ID: 20231223_model_decisions
Revises: fca3fa44a852
Create Date: 2024-12-23 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '20231223_model_decisions'
down_revision: Union[str, None] = 'fca3fa44a852'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create model_decisions table
    op.create_table(
        'model_decisions',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('timestamp', sa.DateTime(), nullable=False),
        sa.Column('symbol', sa.String(length=50), nullable=False),
        sa.Column('timeframe', sa.String(length=10), nullable=False),
        sa.Column('exchange', sa.Enum('BINANCE', 'BYBIT', 'OKX', name='exchange'), nullable=False),
        sa.Column('market_type', sa.Enum('SPOT', 'USDT_M', 'COIN_M', name='markettype'), nullable=False),
        sa.Column('regime_trend', sa.Enum('UP', 'DOWN', 'RANGE', name='regimetrend'), nullable=False),
        sa.Column('regime_volatility', sa.Enum('HIGH', 'LOW', 'NORMAL', name='regimevolatility'), nullable=False),
        sa.Column('predicted_direction', sa.Enum('BUY', 'SELL', 'HOLD', 'NO_TRADE', name='signaldirection'), nullable=False),
        sa.Column('confidence', sa.Float(), nullable=False),
        sa.Column('probabilities', sa.JSON(), nullable=False),
        sa.Column('entry_price', sa.Float(), nullable=False),
        sa.Column('stop_loss', sa.Float(), nullable=False),
        sa.Column('take_profit', sa.Float(), nullable=False),
        sa.Column('actual_outcome', sa.String(length=20), nullable=True),
        sa.Column('outcome_pnl', sa.Float(), nullable=True),
        sa.Column('outcome_timestamp', sa.DateTime(), nullable=True),
        sa.Column('error_type', sa.String(length=30), nullable=True),
        sa.Column('max_favorable_excursion', sa.Float(), nullable=True),
        sa.Column('max_adverse_excursion', sa.Float(), nullable=True),
        sa.Column('features_snapshot', sa.JSON(), nullable=True),
        sa.Column('model_version', sa.String(length=50), nullable=False),
        sa.Column('horizon_candles', sa.Integer(), nullable=False),
        sa.Column('threshold_used', sa.Float(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_model_decisions_lookup', 'model_decisions', ['symbol', 'timeframe', 'timestamp'], unique=False)
    op.create_index('ix_model_decisions_outcome', 'model_decisions', ['actual_outcome'], unique=False)
    op.create_index('ix_model_decisions_model', 'model_decisions', ['model_version'], unique=False)
    
    # Create threshold_configs table
    op.create_table(
        'threshold_configs',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('symbol_group', sa.Integer(), nullable=False),
        sa.Column('timeframe', sa.String(length=10), nullable=False),
        sa.Column('regime_key', sa.String(length=20), nullable=False),
        sa.Column('threshold', sa.Float(), nullable=False),
        sa.Column('total_decisions', sa.Integer(), nullable=False, default=0),
        sa.Column('correct_decisions', sa.Integer(), nullable=False, default=0),
        sa.Column('false_positives', sa.Integer(), nullable=False, default=0),
        sa.Column('false_negatives', sa.Integer(), nullable=False, default=0),
        sa.Column('last_optimized_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('symbol_group', 'timeframe', 'regime_key', name='uq_threshold_config')
    )
    op.create_index('ix_threshold_configs_lookup', 'threshold_configs', ['symbol_group', 'timeframe', 'regime_key'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_threshold_configs_lookup', table_name='threshold_configs')
    op.drop_table('threshold_configs')
    
    op.drop_index('ix_model_decisions_model', table_name='model_decisions')
    op.drop_index('ix_model_decisions_outcome', table_name='model_decisions')
    op.drop_index('ix_model_decisions_lookup', table_name='model_decisions')
    op.drop_table('model_decisions')


