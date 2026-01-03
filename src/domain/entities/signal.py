"""
Signal domain entity.

DEPRECATED: This module re-exports from src.core.entities.signal for backwards compatibility.
New code should import directly from src.core.entities.signal.
"""
from src.core.entities.signal import Signal, SignalDirection, SignalOutcome

__all__ = [
    "Signal",
    "SignalDirection",
    "SignalOutcome",
]
