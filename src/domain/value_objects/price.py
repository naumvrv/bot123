"""
Price value objects.

DEPRECATED: This module re-exports from src.core.value_objects.price for backwards compatibility.
New code should import directly from src.core.value_objects.price.
"""
from src.core.value_objects.price import Price, PriceRange

__all__ = [
    "Price",
    "PriceRange",
]
