"""
Адаптеры для ML моделей.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from src.ml.contracts import PredictionInput, PredictionResult

if TYPE_CHECKING:
    from src.strategy.ml_engine.model import MLModel


class MLModelPredictor:
    """
    Адаптер для MLModel, реализующий Predictor Protocol.
    
    Позволяет использовать MLModel через type-safe контракты без изменения
    существующего интерфейса MLModel.
    """
    
    def __init__(self, model: MLModel) -> None:
        """
        Args:
            model: экземпляр MLModel для адаптации
        """
        self._model = model
    
    def predict(self, input_data: PredictionInput) -> PredictionResult:
        """
        Сделать предсказание через ML модель.
        
        Args:
            input_data: входные данные для предсказания
            
        Returns:
            результат предсказания
        """
        # Вызываем predict_decision из MLModel с параметрами из input_data
        ml_decision = self._model.predict_decision(
            features=input_data.features,
            symbol=input_data.symbol,
            timeframe=input_data.timeframe,
            regime_trend=input_data.regime_trend,
            regime_volatility=input_data.regime_volatility,
            symbol_group=input_data.symbol_group,
            use_adaptive=input_data.use_adaptive,
        )
        
        # Преобразуем MLDecision в PredictionResult (immutable contract)
        return PredictionResult(
            direction=ml_decision.direction,
            confidence=ml_decision.confidence,
            adjusted_confidence=ml_decision.adjusted_confidence,
            threshold_used=ml_decision.threshold_used,
            decision_score=ml_decision.decision_score,
            risk_level=ml_decision.risk_level,
            expected_win_rate=ml_decision.expected_win_rate,
            expected_move=ml_decision.expected_move,
            probabilities=ml_decision.probabilities,
            model_version=ml_decision.model_version,
        )
    
    @property
    def is_fitted(self) -> bool:
        """Проверить, обучена ли модель."""
        return self._model.is_fitted
    
    @property
    def version(self) -> str:
        """Получить версию модели."""
        return self._model.version

