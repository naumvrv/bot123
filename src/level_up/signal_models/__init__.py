"""
Signal Models — обёртки над ML моделями.

Сигнал — это гипотеза, допущенная ТОЛЬКО в правильном контексте.

Модели:
- TrendContinuation (основная, самая безопасная) — текущий ML
- Pullback (опционально) — не реализована
- Breakout (выключена) — не реализована

SignalModel НИКОГДА не проверяет риск.
Она только говорит: "в этом режиме ИНОГДА это работало".
"""
from src.level_up.signal_models.protocols import (
    SignalModelProtocol,
    SignalModelResult,
)
from src.level_up.signal_models.trend_continuation import TrendContinuationAdapter

__all__ = [
    "SignalModelProtocol",
    "SignalModelResult",
    "TrendContinuationAdapter",
]

