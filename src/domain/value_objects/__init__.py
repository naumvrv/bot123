"""
Domain value objects module.

DEPRECATED: This module re-exports from src.core.value_objects for backwards compatibility.
New code should import directly from src.core.value_objects.
"""
from __future__ import annotations

from src.core.value_objects.confidence import Confidence
from src.core.value_objects.timeframe import Timeframe
from src.core.value_objects.price import Price, PriceRange

__all__ = [
    "Confidence",
    "Timeframe",
    "Price",
    "PriceRange",
]
