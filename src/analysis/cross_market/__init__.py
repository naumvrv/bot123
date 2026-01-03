"""
Cross-market analysis module.

Contains:
- calculator.py: Pure calculation functions (no IO)
- correlation.py: Legacy classes with IO (deprecated)

New code should use:
- CrossMarketCalculator for pure calculations
- CrossMarketService from src.data.services for IO + calculations
"""
from src.analysis.cross_market.calculator import (
    CrossMarketCalculator,
    candles_to_returns,
    candles_to_volumes,
)
from src.analysis.cross_market.correlation import (
    CrossMarketAnalyzer,
    CrossMarketFeatures,
    calculate_cross_market_features,
)
from src.analysis.contracts import CrossMarketSnapshot

__all__ = [
    # New API (pure calculations)
    "CrossMarketCalculator",
    "CrossMarketSnapshot",
    "candles_to_returns",
    "candles_to_volumes",
    # Legacy API (backwards compatibility)
    "CrossMarketAnalyzer",
    "CrossMarketFeatures",
    "calculate_cross_market_features",
]
