"""
Market domain entities.

DEPRECATED: This module re-exports from src.core.entities.market for backwards compatibility.
New code should import directly from src.core.entities.market.
"""
from src.core.entities.market import (
    MarketState,
    OHLCV,
    Regime,
    TrendType,
    VolatilityLevel,
)

__all__ = [
    "TrendType",
    "VolatilityLevel",
    "Regime",
    "OHLCV",
    "MarketState",
]
