"""
Domain entities module.

DEPRECATED: This module re-exports from src.core.entities for backwards compatibility.
New code should import directly from src.core.entities.
"""
from __future__ import annotations

from src.core.entities.signal import Signal, SignalDirection, SignalOutcome
from src.core.entities.market import MarketState, Regime

__all__ = [
    "Signal",
    "SignalDirection",
    "SignalOutcome",
    "MarketState",
    "Regime",
]
