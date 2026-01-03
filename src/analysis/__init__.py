"""
Market analysis module.

Provides technical analysis calculations and regime detection.
All outputs are FACTS/DATA - decision logic belongs in strategy/signals.
"""
from src.analysis.indicators import (
    calculate_adx,
    calculate_atr,
    calculate_ema,
    calculate_rsi,
    calculate_slope,
    calculate_volume_ma,
    calculate_vwap,
)
from src.analysis.contracts import (
    CrossMarketSnapshot,
    RegimeSnapshot,
    RegimeDetectorProtocol,
    CrossMarketCalculatorProtocol,
    regime_to_ml_context,
    ml_context_to_regime_enums,
)

__all__ = [
    # Indicators
    "calculate_ema",
    "calculate_atr",
    "calculate_rsi",
    "calculate_adx",
    "calculate_volume_ma",
    "calculate_vwap",
    "calculate_slope",
    # Contracts
    "RegimeSnapshot",
    "CrossMarketSnapshot",
    "RegimeDetectorProtocol",
    "CrossMarketCalculatorProtocol",
    "regime_to_ml_context",
    "ml_context_to_regime_enums",
]
