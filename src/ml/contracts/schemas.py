"""
Protocol definitions для ML predictions.
"""
from __future__ import annotations

from typing import Protocol

from src.ml.contracts.inputs import PredictionInput
from src.ml.contracts.outputs import PredictionResult


class Predictor(Protocol):
    """
    Protocol для ML предсказателей.
    
    Определяет контракт, который должны реализовывать все ML модели.
    Позволяет заменять реализацию модели без изменения бизнес-кода.
    """
    
    def predict(self, input_data: PredictionInput) -> PredictionResult:
        """
        Сделать предсказание.
        
        Args:
            input_data: входные данные для предсказания
            
        Returns:
            результат предсказания
        """
        ...
    
    @property
    def is_fitted(self) -> bool:
        """Проверить, обучена ли модель."""
        ...
    
    @property
    def version(self) -> str:
        """Получить версию модели."""
        ...

