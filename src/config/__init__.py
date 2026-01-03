"""
Модуль конфигурации.
"""
from src.config.constants import (
    CCXT_TIMEFRAME_MAP,
    DECISION_BUCKET_NORMAL_THRESHOLD,
    DECISION_BUCKET_STRONG_THRESHOLD,
    DECISION_BUCKET_WEAK_THRESHOLD,
    FEATURE_NAMES,
    MAJOR_ALTS,
    MIN_DAILY_VOLUME_USD,
    STABLE_COIN_BASES,
    TIMEFRAME_ID_MAP,
    TIMEFRAME_MINUTES,
    DecisionBucket,
    RegimeTrend,
    RegimeVolatility,
    SignalDirection,
    SignalEventType,
    SymbolGroup,
    TradingSession,
)
from src.config.logging import get_logger, setup_logging
from src.config.settings import (
    Exchange,
    FrequencyProfile,
    IndicatorConfig,
    LiquidityConfig,
    MarketType,
    SelectionMode,
    Settings,
    SubscriptionLevel,
    TimeframeConfig,
    VolatilityConfig,
    get_settings,
)

__all__ = [
    # Settings
    "Settings",
    "get_settings",
    "Exchange",
    "MarketType",
    "SelectionMode",
    "FrequencyProfile",
    "SubscriptionLevel",
    "TimeframeConfig",
    "IndicatorConfig",
    "LiquidityConfig",
    "VolatilityConfig",
    # Logging
    "setup_logging",
    "get_logger",
    # Constants
    "SignalDirection",
    "SignalEventType",
    "RegimeTrend",
    "RegimeVolatility",
    "TradingSession",
    "SymbolGroup",
    "DecisionBucket",
    "DECISION_BUCKET_STRONG_THRESHOLD",
    "DECISION_BUCKET_NORMAL_THRESHOLD",
    "DECISION_BUCKET_WEAK_THRESHOLD",
    "TIMEFRAME_MINUTES",
    "CCXT_TIMEFRAME_MAP",
    "FEATURE_NAMES",
    "TIMEFRAME_ID_MAP",
    "MAJOR_ALTS",
    "STABLE_COIN_BASES",
    "MIN_DAILY_VOLUME_USD",
]

