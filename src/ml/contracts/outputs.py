"""
Output contracts для ML predictions.
"""
from __future__ import annotations

from dataclasses import dataclass

from src.config import SignalDirection


@dataclass(frozen=True)
class PredictionResult:
    """
    Результат ML предсказания.
    
    Immutable dataclass с типизированными полями.
    """
    
    direction: SignalDirection
    confidence: float
    adjusted_confidence: float | None
    threshold_used: float | None
    decision_score: float | None
    risk_level: float | None
    expected_win_rate: float | None
    expected_move: float | None
    probabilities: dict[str, float]
    model_version: str
    
    def should_trade(self) -> bool:
        """Следует ли открывать позицию."""
        if self.direction in (SignalDirection.HOLD, SignalDirection.NO_TRADE):
            return False
        if self.decision_score is not None:
            return self.decision_score > 0
        return True

