"""
Data services module.

Contains services that combine data collection (IO) with processing.
"""
from src.data.services.cross_market_service import (
    CrossMarketService,
    get_cross_market_features,
)

__all__ = [
    "CrossMarketService",
    "get_cross_market_features",
]

