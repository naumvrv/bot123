"""
ML Decision Context - формализованный контекст решения ML модели.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from src.config import RegimeTrend, RegimeVolatility, SignalDirection


@dataclass
class MLDecisionContext:
    """
    Формализованный контекст решения ML модели.
    
    Объединяет все данные о решении в одну структуру для удобной передачи
    между слоями архитектуры.
    """

    direction: SignalDirection
    raw_confidence: float
    adjusted_confidence: float
    decision_score: float
    regime_trend: RegimeTrend
    regime_volatility: RegimeVolatility
    risk_level: float  # 0.0-1.0, где LOW=0-0.33, MEDIUM=0.34-0.66, HIGH=0.67-1.0
    rr_ratio: float
    threshold_used: float

    def get_risk_level_category(self) -> str:
        """
        Получить категорию уровня риска.
        
        Returns:
            "LOW" | "MEDIUM" | "HIGH"
        """
        if self.risk_level <= 0.33:
            return "LOW"
        elif self.risk_level <= 0.66:
            return "MEDIUM"
        else:
            return "HIGH"

    def to_dict(self) -> dict[str, Any]:
        """Преобразовать в словарь."""
        return {
            "direction": self.direction.value,
            "raw_confidence": self.raw_confidence,
            "adjusted_confidence": self.adjusted_confidence,
            "decision_score": self.decision_score,
            "regime_trend": self.regime_trend.value,
            "regime_volatility": self.regime_volatility.value,
            "risk_level": self.risk_level,
            "risk_level_category": self.get_risk_level_category(),
            "rr_ratio": self.rr_ratio,
            "threshold_used": self.threshold_used,
        }

