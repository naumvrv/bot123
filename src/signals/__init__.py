"""
Модуль сигналов.
"""
from src.signals.generator import SignalCandidate, SignalGenerator
from src.signals.validator import SignalValidator, ValidationResult

__all__ = [
    "SignalCandidate",
    "SignalGenerator",
    "SignalValidator",
    "ValidationResult",
]

