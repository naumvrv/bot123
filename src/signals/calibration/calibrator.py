"""
Интерфейс калибровки confidence для будущего использования.
"""
from __future__ import annotations

from typing import Protocol


class SignalOutcome:
    """Исход сигнала для калибровки."""

    confidence: float
    outcome: str  # "tp" | "sl" | "expired"


class ConfidenceCalibrator(Protocol):
    """
    Интерфейс калибровщика confidence.
    
    Подготовлен для будущего использования, пока не реализован.
    """

    def fit(self, outcomes: list[SignalOutcome]) -> None:
        """
        Обучить калибровщик на исторических данных.
        
        Args:
            outcomes: список исходов сигналов с confidence
        """
        ...

    def transform(self, confidence: float) -> float:
        """
        Преобразовать confidence с учетом калибровки.
        
        Args:
            confidence: исходный confidence [0, 1]
            
        Returns:
            откалиброванный confidence [0, 1]
        """
        ...


class SimpleCalibrator:
    """
    Простая реализация калибровщика (заглушка).
    
    В будущем можно заменить на Platt scaling, Isotonic regression и т.д.
    """

    def __init__(self) -> None:
        self._fitted = False

    def fit(self, outcomes: list[SignalOutcome]) -> None:
        """Обучить калибровщик."""
        # TODO: реализовать калибровку
        self._fitted = True

    def transform(self, confidence: float) -> float:
        """
        Преобразовать confidence.
        
        Пока возвращает исходное значение (identity function).
        """
        if not self._fitted:
            return confidence
        # TODO: применить калибровку
        return confidence



