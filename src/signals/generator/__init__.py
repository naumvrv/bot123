"""
Модуль генерации сигналов.
"""
from src.signals.generator.signal_generator import SignalCandidate, SignalGenerator
from src.signals.generator.async_generator import AsyncSignalGenerator, AsyncGeneratorResult

__all__ = [
    "SignalGenerator",
    "SignalCandidate",
    "AsyncSignalGenerator",
    "AsyncGeneratorResult",
]

