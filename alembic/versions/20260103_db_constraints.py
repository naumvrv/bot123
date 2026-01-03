"""Add database constraints and partial unique index for signals.

Revision ID: 20260103_db_constraints
Revises: 20260105_scheduled_tasks
Create Date: 2026-01-03

This migration:
1. Replaces the full unique constraint on signals with a partial unique index
   (only for active signals) to allow storing signal history
2. Adds CHECK constraints for domain validation
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '20260103_db_constraints'
down_revision = '20260105_scheduled_tasks'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Drop the existing unique constraint on signals that prevents history
    op.drop_constraint('uq_active_signal', 'signals', type_='unique')
    
    # Create a partial unique index for active signals only
    # This allows storing historical (inactive) signals while preventing
    # duplicate active signals for the same instrument/timeframe
    op.execute("""
        CREATE UNIQUE INDEX ix_active_signal_unique 
        ON signals (exchange, market_type, symbol, timeframe) 
        WHERE is_active = true
    """)
    
    # Add CHECK constraints for signals
    op.execute("""
        ALTER TABLE signals 
        ADD CONSTRAINT ck_signals_confidence 
        CHECK (confidence >= 0 AND confidence <= 1)
    """)
    
    op.execute("""
        ALTER TABLE signals 
        ADD CONSTRAINT ck_signals_risk_reward 
        CHECK (risk_reward >= 0)
    """)
    
    op.execute("""
        ALTER TABLE signals 
        ADD CONSTRAINT ck_signals_entry_price 
        CHECK (entry_price > 0)
    """)
    
    op.execute("""
        ALTER TABLE signals 
        ADD CONSTRAINT ck_signals_stop_loss 
        CHECK (stop_loss > 0)
    """)
    
    op.execute("""
        ALTER TABLE signals 
        ADD CONSTRAINT ck_signals_tp1 
        CHECK (tp1 > 0)
    """)
    
    op.execute("""
        ALTER TABLE signals 
        ADD CONSTRAINT ck_signals_tp2 
        CHECK (tp2 > 0)
    """)
    
    op.execute("""
        ALTER TABLE signals 
        ADD CONSTRAINT ck_signals_tp3 
        CHECK (tp3 > 0)
    """)
    
    # Add CHECK constraints for user_settings
    op.execute("""
        ALTER TABLE user_settings 
        ADD CONSTRAINT ck_user_settings_confidence_threshold 
        CHECK (confidence_threshold >= 0 AND confidence_threshold <= 1)
    """)
    
    op.execute("""
        ALTER TABLE user_settings 
        ADD CONSTRAINT ck_user_settings_min_rr 
        CHECK (min_rr >= 0)
    """)
    
    op.execute("""
        ALTER TABLE user_settings 
        ADD CONSTRAINT ck_user_settings_top_n 
        CHECK (top_n > 0)
    """)
    
    # Add CHECK constraints for user_profiles
    op.execute("""
        ALTER TABLE user_profiles 
        ADD CONSTRAINT ck_user_profiles_interface_level 
        CHECK (interface_level IN ('beginner', 'advanced', 'pro'))
    """)
    
    op.execute("""
        ALTER TABLE user_profiles 
        ADD CONSTRAINT ck_user_profiles_risk_profile 
        CHECK (risk_profile IN ('conservative', 'balanced', 'aggressive'))
    """)
    
    op.execute("""
        ALTER TABLE user_profiles 
        ADD CONSTRAINT ck_user_profiles_analysis_mode 
        CHECK (analysis_mode IN ('market_scan', 'watchlist', 'both'))
    """)
    
    # Add CHECK constraints for scheduled_tasks
    op.execute("""
        ALTER TABLE scheduled_tasks 
        ADD CONSTRAINT ck_scheduled_tasks_interval_seconds 
        CHECK (interval_seconds > 0)
    """)
    
    op.execute("""
        ALTER TABLE scheduled_tasks 
        ADD CONSTRAINT ck_scheduled_tasks_priority 
        CHECK (priority >= 1 AND priority <= 4)
    """)
    
    op.execute("""
        ALTER TABLE scheduled_tasks 
        ADD CONSTRAINT ck_scheduled_tasks_run_count 
        CHECK (run_count >= 0)
    """)
    
    op.execute("""
        ALTER TABLE scheduled_tasks 
        ADD CONSTRAINT ck_scheduled_tasks_error_count 
        CHECK (error_count >= 0)
    """)
    
    # Add CHECK constraints for notifications
    op.execute("""
        ALTER TABLE notifications 
        ADD CONSTRAINT ck_notifications_status 
        CHECK (status IN ('pending', 'sent', 'failed', 'retrying'))
    """)
    
    op.execute("""
        ALTER TABLE notifications 
        ADD CONSTRAINT ck_notifications_attempts 
        CHECK (attempts >= 0)
    """)


def downgrade() -> None:
    # Remove CHECK constraints from notifications
    op.execute("ALTER TABLE notifications DROP CONSTRAINT IF EXISTS ck_notifications_attempts")
    op.execute("ALTER TABLE notifications DROP CONSTRAINT IF EXISTS ck_notifications_status")
    
    # Remove CHECK constraints from scheduled_tasks
    op.execute("ALTER TABLE scheduled_tasks DROP CONSTRAINT IF EXISTS ck_scheduled_tasks_error_count")
    op.execute("ALTER TABLE scheduled_tasks DROP CONSTRAINT IF EXISTS ck_scheduled_tasks_run_count")
    op.execute("ALTER TABLE scheduled_tasks DROP CONSTRAINT IF EXISTS ck_scheduled_tasks_priority")
    op.execute("ALTER TABLE scheduled_tasks DROP CONSTRAINT IF EXISTS ck_scheduled_tasks_interval_seconds")
    
    # Remove CHECK constraints from user_profiles
    op.execute("ALTER TABLE user_profiles DROP CONSTRAINT IF EXISTS ck_user_profiles_analysis_mode")
    op.execute("ALTER TABLE user_profiles DROP CONSTRAINT IF EXISTS ck_user_profiles_risk_profile")
    op.execute("ALTER TABLE user_profiles DROP CONSTRAINT IF EXISTS ck_user_profiles_interface_level")
    
    # Remove CHECK constraints from user_settings
    op.execute("ALTER TABLE user_settings DROP CONSTRAINT IF EXISTS ck_user_settings_top_n")
    op.execute("ALTER TABLE user_settings DROP CONSTRAINT IF EXISTS ck_user_settings_min_rr")
    op.execute("ALTER TABLE user_settings DROP CONSTRAINT IF EXISTS ck_user_settings_confidence_threshold")
    
    # Remove CHECK constraints from signals
    op.execute("ALTER TABLE signals DROP CONSTRAINT IF EXISTS ck_signals_tp3")
    op.execute("ALTER TABLE signals DROP CONSTRAINT IF EXISTS ck_signals_tp2")
    op.execute("ALTER TABLE signals DROP CONSTRAINT IF EXISTS ck_signals_tp1")
    op.execute("ALTER TABLE signals DROP CONSTRAINT IF EXISTS ck_signals_stop_loss")
    op.execute("ALTER TABLE signals DROP CONSTRAINT IF EXISTS ck_signals_entry_price")
    op.execute("ALTER TABLE signals DROP CONSTRAINT IF EXISTS ck_signals_risk_reward")
    op.execute("ALTER TABLE signals DROP CONSTRAINT IF EXISTS ck_signals_confidence")
    
    # Drop the partial unique index
    op.execute("DROP INDEX IF EXISTS ix_active_signal_unique")
    
    # Recreate the original unique constraint
    op.create_unique_constraint('uq_active_signal', 'signals', ['exchange', 'market_type', 'symbol', 'timeframe'])

