"""
Core domain module.

Contains domain entities, value objects and invariants.
This is the heart of the domain model - pure business concepts
without any infrastructure dependencies.

Note: Technical utilities have been moved to:
- src/common/ - for logging, retry, types
- src/config/ - for settings
"""
from src.core.entities import (
    Signal,
    SignalDirection,
    SignalOutcome,
    MarketState,
    Regime,
    TrendType,
    VolatilityLevel,
    OHLCV,
)
from src.core.value_objects import (
    Confidence,
    MIN_CONFIDENCE,
    HIGH_CONFIDENCE,
    VERY_HIGH_CONFIDENCE,
    Timeframe,
    TimeframeUnit,
    VALID_TIMEFRAMES,
    TF_1M,
    TF_5M,
    TF_15M,
    TF_1H,
    TF_4H,
    TF_1D,
    Price,
    PriceRange,
)

__all__ = [
    # Entities
    "Signal",
    "SignalDirection",
    "SignalOutcome",
    "MarketState",
    "Regime",
    "TrendType",
    "VolatilityLevel",
    "OHLCV",
    # Value Objects
    "Confidence",
    "MIN_CONFIDENCE",
    "HIGH_CONFIDENCE",
    "VERY_HIGH_CONFIDENCE",
    "Timeframe",
    "TimeframeUnit",
    "VALID_TIMEFRAMES",
    "TF_1M",
    "TF_5M",
    "TF_15M",
    "TF_1H",
    "TF_4H",
    "TF_1D",
    "Price",
    "PriceRange",
]
