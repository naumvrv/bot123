"""
Timeframe value object.

DEPRECATED: This module re-exports from src.core.value_objects.timeframe for backwards compatibility.
New code should import directly from src.core.value_objects.timeframe.
"""
from src.core.value_objects.timeframe import (
    Timeframe,
    TimeframeUnit,
    VALID_TIMEFRAMES,
    TF_1D,
    TF_1H,
    TF_1M,
    TF_4H,
    TF_5M,
    TF_15M,
)

__all__ = [
    "TimeframeUnit",
    "VALID_TIMEFRAMES",
    "Timeframe",
    "TF_1M",
    "TF_5M",
    "TF_15M",
    "TF_1H",
    "TF_4H",
    "TF_1D",
]
