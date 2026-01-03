"""
Domain value objects module.

Value objects are immutable objects defined by their attributes.
"""
from __future__ import annotations

from src.core.value_objects.confidence import (
    Confidence,
    HIGH_CONFIDENCE,
    MIN_CONFIDENCE,
    VERY_HIGH_CONFIDENCE,
)
from src.core.value_objects.timeframe import (
    Timeframe,
    TimeframeUnit,
    VALID_TIMEFRAMES,
    TF_1M,
    TF_5M,
    TF_15M,
    TF_1H,
    TF_4H,
    TF_1D,
)
from src.core.value_objects.price import Price, PriceRange

__all__ = [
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

