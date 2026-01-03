"""
Domain layer module.

DEPRECATED: This module re-exports from src.core for backwards compatibility.
New code should import directly from src.core.

Contains core domain entities, value objects, and events
that represent the business concepts of the trading signal system.
"""
from __future__ import annotations

# Re-export from core for backwards compatibility
from src.core.entities import Signal, SignalDirection, SignalOutcome, MarketState, Regime
from src.core.value_objects import Confidence, Timeframe, Price

__all__ = [
    # Entities
    "Signal",
    "MarketState",
    "Regime",
    # Enums
    "SignalDirection",
    "SignalOutcome",
    # Value objects
    "Confidence",
    "Timeframe",
    "Price",
]
