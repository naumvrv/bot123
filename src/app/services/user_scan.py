"""
User scan settings service.

Provides user scan settings from the database without coupling
the scanner to DB operations.

Addresses ERROR-25 by isolating DB access from scanning logic.
"""
from __future__ import annotations

from dataclasses import dataclass

from src.config import Exchange, MarketType, SelectionMode, get_logger
from src.storage import UserRepository, get_async_session

logger = get_logger(__name__)


@dataclass
class UserScanSettings:
    """User-specific scan settings."""
    
    # Market selection
    exchange: Exchange
    market_type: MarketType
    selection_mode: SelectionMode
    
    # Instrument selection
    top_n: int
    timeframes: list[str]
    
    # Validation thresholds
    confidence_threshold: float
    min_rr: float
    regime_filter_enabled: bool
    
    # User identification
    user_id: int  # Internal DB user ID
    tg_user_id: int  # Telegram user ID


async def get_user_scan_settings(tg_user_id: int) -> UserScanSettings | None:
    """
    Get scan settings for a Telegram user.
    
    Args:
        tg_user_id: Telegram user ID
        
    Returns:
        UserScanSettings or None if user not found or has no settings
    """
    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(tg_user_id)
        
        if not user or not user.settings:
            logger.debug(f"No settings found for user {tg_user_id}")
            return None
        
        settings = user.settings
        
        return UserScanSettings(
            exchange=settings.exchange,
            market_type=settings.market_type,
            selection_mode=settings.selection_mode,
            top_n=settings.top_n,
            timeframes=settings.timeframes,
            confidence_threshold=settings.confidence_threshold,
            min_rr=settings.min_rr,
            regime_filter_enabled=settings.regime_filter_enabled,
            user_id=user.id,
            tg_user_id=user.tg_user_id,
        )


async def get_user_by_tg_id(tg_user_id: int):
    """
    Get user by Telegram ID.
    
    Args:
        tg_user_id: Telegram user ID
        
    Returns:
        User model or None
    """
    async with get_async_session() as session:
        repo = UserRepository(session)
        return await repo.get_by_tg_id(tg_user_id)

