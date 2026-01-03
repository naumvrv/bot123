"""
Confidence value object.

DEPRECATED: This module re-exports from src.core.value_objects.confidence for backwards compatibility.
New code should import directly from src.core.value_objects.confidence.
"""
from src.core.value_objects.confidence import (
    Confidence,
    HIGH_CONFIDENCE,
    MIN_CONFIDENCE,
    VERY_HIGH_CONFIDENCE,
)

__all__ = [
    "Confidence",
    "MIN_CONFIDENCE",
    "HIGH_CONFIDENCE",
    "VERY_HIGH_CONFIDENCE",
]
