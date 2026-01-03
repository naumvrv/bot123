"""
Market regime detection module.

Provides regime detection using EMA, ADX and ATR indicators.
Returns FACTS only - decision logic belongs in strategy/signals layer.
"""
from src.analysis.regime_detector.detector import (
    EmaAdxAtrRegimeDetector,
    Regime,
    RegimeDetectionConfig,
    RegimeDetector,
    detect_regime,
    detect_regime_snapshot,
)
from src.analysis.contracts import RegimeSnapshot

__all__ = [
    # New API
    "EmaAdxAtrRegimeDetector",
    "RegimeDetectionConfig",
    "RegimeSnapshot",
    "detect_regime_snapshot",
    # Legacy API (backwards compatibility)
    "Regime",
    "RegimeDetector",
    "detect_regime",
]
