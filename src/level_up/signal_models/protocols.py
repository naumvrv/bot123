"""
Signal Model протоколы и контракты.

SignalModel:
  input: MarketSnapshot (содержит MarketRegime + MarketData)
  output: SignalModelResult (SignalCandidate | None)

SignalModel НИКОГДА не проверяет риск.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from src.level_up.data_snapshot.contracts import MarketSnapshot
    from src.signals.generator.signal_generator import SignalCandidate


@dataclass
class SignalModelResult:
    """
    Результат работы SignalModel.
    
    Содержит кандидата на сигнал или информацию о том,
    почему сигнала нет.
    """
    
    # Кандидат (None = HOLD)
    candidate: "SignalCandidate | None" = None
    
    # Причина отсутствия сигнала
    hold_reason: str | None = None
    
    # Метаданные модели
    model_id: str = ""
    model_version: str = ""
    inference_time_ms: float = 0.0
    
    # Ошибка (если была)
    error: str | None = None
    
    @property
    def has_signal(self) -> bool:
        """Есть ли сигнал."""
        return self.candidate is not None
    
    @property
    def is_hold(self) -> bool:
        """Результат = HOLD (нет сигнала)."""
        return self.candidate is None and self.error is None
    
    @property
    def is_error(self) -> bool:
        """Была ли ошибка."""
        return self.error is not None
    
    @classmethod
    def hold(cls, reason: str, model_id: str = "") -> "SignalModelResult":
        """Создать результат HOLD."""
        return cls(
            candidate=None,
            hold_reason=reason,
            model_id=model_id,
        )
    
    @classmethod
    def signal(
        cls,
        candidate: "SignalCandidate",
        model_id: str = "",
        model_version: str = "",
        inference_time_ms: float = 0.0,
    ) -> "SignalModelResult":
        """Создать результат с сигналом."""
        return cls(
            candidate=candidate,
            model_id=model_id,
            model_version=model_version,
            inference_time_ms=inference_time_ms,
        )
    
    @classmethod
    def error_result(cls, error: str, model_id: str = "") -> "SignalModelResult":
        """Создать результат с ошибкой."""
        return cls(
            candidate=None,
            error=error,
            model_id=model_id,
        )


class SignalModelProtocol(Protocol):
    """
    Протокол для Signal Models.
    
    Любая модель должна реализовывать этот интерфейс.
    """
    
    @property
    def model_id(self) -> str:
        """Идентификатор модели."""
        ...
    
    @property
    def is_enabled(self) -> bool:
        """Включена ли модель."""
        ...
    
    async def predict(
        self,
        snapshot: "MarketSnapshot",
    ) -> SignalModelResult:
        """
        Сгенерировать сигнал на основе MarketSnapshot.
        
        ВАЖНО: 
        - Модель НЕ проверяет риски
        - Модель НЕ проверяет WhaleContext
        - Модель только генерирует гипотезу
        
        Args:
            snapshot: срез рынка
            
        Returns:
            SignalModelResult с кандидатом или HOLD
        """
        ...
    
    def should_activate(self, snapshot: "MarketSnapshot") -> bool:
        """
        Проверить, должна ли модель активироваться.
        
        Например:
        - TrendContinuation активируется только при trend != RANGE
        - Pullback активируется только при откате в тренде
        
        Args:
            snapshot: срез рынка
            
        Returns:
            True если модель должна работать
        """
        ...

