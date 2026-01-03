"""
Rule-based объяснения сигналов для UX.
"""
from __future__ import annotations

from dataclasses import dataclass

from src.analysis.regime_detector import Regime
from src.strategy.ml_engine import FeaturesSnapshot


@dataclass
class SignalExplanation:
    """
    Rule-based объяснение сигнала.
    
    Генерируется на основе технических индикаторов и режима рынка,
    не влияет на ML решение, только на UX.
    """

    trend_reason: str
    momentum_reason: str
    volatility_reason: str
    volume_reason: str

    def to_list(self) -> list[str]:
        """Преобразовать в список строк для отображения."""
        reasons = []
        if self.trend_reason:
            reasons.append(self.trend_reason)
        if self.momentum_reason:
            reasons.append(self.momentum_reason)
        if self.volatility_reason:
            reasons.append(self.volatility_reason)
        if self.volume_reason:
            reasons.append(self.volume_reason)
        return reasons

    def get_short_summary(self, max_items: int = 3) -> list[str]:
        """
        Получить короткое резюме (для Beginner режима).
        
        Args:
            max_items: максимальное количество пунктов
            
        Returns:
            список строк с объяснениями
        """
        all_reasons = self.to_list()
        return all_reasons[:max_items]



