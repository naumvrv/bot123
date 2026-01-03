"""Drop market data cache tables (candles, derivatives_metrics, instruments_snapshots).

Revision ID: 20260103_drop_market_cache
Revises: 20260103_db_constraints
Create Date: 2026-01-03

This migration removes tables used for caching market data in the DB.
Per project policy (forbid_market_data_cache), market data should be
fetched directly from exchange APIs during calculations, not stored in DB.

Tables dropped:
- candles: OHLCV candle data
- derivatives_metrics: OI and funding rate data
- instruments_snapshots: ranked instrument lists

These tables will be recreated if downgraded.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision = '20260103_drop_market_cache'
down_revision = '20260103_db_constraints'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Drop instruments_snapshots table
    op.drop_table('instruments_snapshots')
    
    # Drop derivatives_metrics table
    op.drop_table('derivatives_metrics')
    
    # Drop candles table
    op.drop_table('candles')


def downgrade() -> None:
    # Recreate candles table
    op.create_table(
        'candles',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('exchange', sa.Enum('BINANCE', 'BYBIT', 'OKX', name='exchange'), nullable=False),
        sa.Column('market_type', sa.Enum('SPOT', 'FUTURES', 'MARGIN', name='markettype'), nullable=False),
        sa.Column('symbol', sa.String(length=50), nullable=False),
        sa.Column('timeframe', sa.String(length=10), nullable=False),
        sa.Column('timestamp', sa.DateTime(), nullable=False),
        sa.Column('open', sa.Numeric(precision=24, scale=8), nullable=False),
        sa.Column('high', sa.Numeric(precision=24, scale=8), nullable=False),
        sa.Column('low', sa.Numeric(precision=24, scale=8), nullable=False),
        sa.Column('close', sa.Numeric(precision=24, scale=8), nullable=False),
        sa.Column('volume', sa.Numeric(precision=24, scale=8), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('exchange', 'market_type', 'symbol', 'timeframe', 'timestamp', name='uq_candle'),
    )
    op.create_index('ix_candles_lookup', 'candles', ['exchange', 'market_type', 'symbol', 'timeframe', 'timestamp'], unique=False)
    
    # Recreate derivatives_metrics table
    op.create_table(
        'derivatives_metrics',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('exchange', sa.Enum('BINANCE', 'BYBIT', 'OKX', name='exchange'), nullable=False),
        sa.Column('symbol', sa.String(length=50), nullable=False),
        sa.Column('timestamp', sa.DateTime(), nullable=False),
        sa.Column('open_interest', sa.Numeric(precision=24, scale=8), nullable=True),
        sa.Column('funding_rate', sa.Numeric(precision=24, scale=8), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('exchange', 'symbol', 'timestamp', name='uq_derivatives_metrics'),
    )
    op.create_index('ix_derivatives_metrics_lookup', 'derivatives_metrics', ['exchange', 'symbol', 'timestamp'], unique=False)
    
    # Recreate instruments_snapshots table
    op.create_table(
        'instruments_snapshots',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('exchange', sa.Enum('BINANCE', 'BYBIT', 'OKX', name='exchange'), nullable=False),
        sa.Column('market_type', sa.Enum('SPOT', 'FUTURES', 'MARGIN', name='markettype'), nullable=False),
        sa.Column('mode', sa.Enum('LIQUIDITY', 'VOLATILITY', 'AUTO', name='selectionmode'), nullable=False),
        sa.Column('ranked_symbols', postgresql.JSON(astext_type=sa.Text()), nullable=False),
        sa.Column('computed_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_instruments_snapshot_lookup', 'instruments_snapshots', ['exchange', 'market_type', 'mode'], unique=False)

