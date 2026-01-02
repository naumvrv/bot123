"""
Outcome-weighted confidence adjuster.

Корректирует raw confidence на основе:
- Исторической точности модели в текущем режиме
- Волатильности
- Калибровки по bins
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from src.config import get_logger
from src.strategy.ml_engine.decision_logger import DecisionLogger, get_decision_logger

logger = get_logger(__name__)


@dataclass
class ConfidenceAdjustmentFactors:
    """Факторы корректировки confidence."""

    # Множители
    regime_multiplier: float = 1.0      # На основе win_rate в режиме
    volatility_multiplier: float = 1.0  # На основе волатильности
    calibration_offset: float = 0.0     # Калибровка (если модель overconfident)

    # Итоговый скорректированный confidence
    adjusted_confidence: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "regime_multiplier": self.regime_multiplier,
            "volatility_multiplier": self.volatility_multiplier,
            "calibration_offset": self.calibration_offset,
            "adjusted_confidence": self.adjusted_confidence,
        }


class ConfidenceAdjuster:
    """
    Корректор confidence на основе исторических данных.
    
    Идея: raw confidence модели не всегда соответствует реальной вероятности успеха.
    Например, если модель показывает 70% confidence, но исторически в этом режиме
    win_rate всего 55%, нужно понизить effective confidence.
    """

    def __init__(
        self,
        decision_logger: DecisionLogger | None = None,
        min_samples_for_adjustment: int = 50,
    ) -> None:
        self._logger = decision_logger
        self.min_samples = min_samples_for_adjustment

        # Кэш факторов
        self._regime_factors: dict[str, float] = {}
        self._calibration_data: dict[str, float] = {}

        # Обновляем кэш при инициализации
        self._update_factors()

    @property
    def logger(self) -> DecisionLogger:
        if self._logger is None:
            self._logger = get_decision_logger()
        return self._logger

    def adjust_confidence(
        self,
        raw_confidence: float,
        regime_trend: int,
        regime_volatility: int,
        symbol_group: int,
        timeframe: str,
    ) -> ConfidenceAdjustmentFactors:
        """
        Скорректировать confidence на основе контекста.
        
        Args:
            raw_confidence: исходный confidence от модели
            regime_trend: 1=UP, -1=DOWN, 0=RANGE
            regime_volatility: 1=HIGH, -1=LOW, 0=NORMAL
            symbol_group: группа символа
            timeframe: таймфрейм
            
        Returns:
            ConfidenceAdjustmentFactors с adjusted_confidence
        """
        factors = ConfidenceAdjustmentFactors()

        # 1. Корректировка на основе режима
        factors.regime_multiplier = self._get_regime_multiplier(
            regime_trend, regime_volatility, symbol_group, timeframe
        )

        # 2. Корректировка на основе волатильности
        factors.volatility_multiplier = self._get_volatility_multiplier(regime_volatility)

        # 3. Калибровка (если модель систематически overconfident/underconfident)
        factors.calibration_offset = self._get_calibration_offset(raw_confidence)

        # Применяем корректировки
        adjusted = raw_confidence * factors.regime_multiplier * factors.volatility_multiplier
        adjusted += factors.calibration_offset

        # Ограничиваем [0, 1]
        factors.adjusted_confidence = max(0.0, min(1.0, adjusted))

        logger.debug(
            f"Confidence adjustment: {raw_confidence:.2f} → {factors.adjusted_confidence:.2f} "
            f"(regime={factors.regime_multiplier:.2f}, vol={factors.volatility_multiplier:.2f}, "
            f"calib={factors.calibration_offset:+.2f})"
        )

        return factors

    def _get_regime_multiplier(
        self,
        regime_trend: int,
        regime_volatility: int,
        symbol_group: int,
        timeframe: str,
    ) -> float:
        """
        Получить множитель на основе исторической точности в режиме.
        
        Если в данном режиме модель работает лучше ожидаемого → multiplier > 1
        Если хуже → multiplier < 1
        """
        # Получаем историческую performance
        perf = self.logger.get_performance_by_context(
            regime_trend=regime_trend,
            regime_volatility=regime_volatility,
            symbol_group=symbol_group,
            timeframe=timeframe,
            min_samples=self.min_samples,
        )

        if perf["sample_size"] < self.min_samples:
            # Недостаточно данных — не корректируем
            return 1.0

        win_rate = perf["win_rate"]

        # Базовый ожидаемый win_rate = 0.5 (random)
        # Если модель показывает confidence X, ожидаем win_rate ≈ X
        # Но если исторически win_rate отличается, корректируем

        # Множитель = historical_wr / expected_wr
        # Но мы не знаем expected_wr для конкретного confidence
        # Используем упрощённую эвристику: сравниваем с 55% (target)

        target_wr = 0.55

        if win_rate >= target_wr:
            # Модель работает хорошо — можно быть смелее
            multiplier = 1.0 + (win_rate - target_wr) * 0.5
        else:
            # Модель работает плохо — понижаем confidence
            multiplier = 1.0 - (target_wr - win_rate) * 0.5

        # Ограничиваем разумными пределами [0.7, 1.3]
        return max(0.7, min(1.3, multiplier))

    def _get_volatility_multiplier(self, regime_volatility: int) -> float:
        """
        Получить множитель на основе волатильности.
        
        Высокая волатильность → понижаем confidence (больше неопределённости)
        Низкая волатильность → немного повышаем (более предсказуемо)
        """
        if regime_volatility == 1:  # HIGH
            return 0.9
        elif regime_volatility == -1:  # LOW
            return 1.05
        else:  # NORMAL
            return 1.0

    def _get_calibration_offset(self, raw_confidence: float) -> float:
        """
        Получить offset для калибровки.
        
        Если модель систематически overconfident (показывает 80%, но accuracy 60%),
        нужно понизить confidence.
        """
        # Получаем данные калибровки из логгера
        analysis = self.logger.analyze_errors(min_samples=self.min_samples)
        calibration = analysis.calibration_by_bin

        if not calibration:
            return 0.0

        # Находим подходящий bin
        bin_name = None
        if raw_confidence < 0.6:
            bin_name = "0.5-0.6"
        elif raw_confidence < 0.7:
            bin_name = "0.6-0.7"
        elif raw_confidence < 0.8:
            bin_name = "0.7-0.8"
        elif raw_confidence < 0.9:
            bin_name = "0.8-0.9"
        else:
            bin_name = "0.9-1.0"

        if bin_name not in calibration:
            return 0.0

        bin_data = calibration[bin_name]

        if bin_data["count"] < self.min_samples:
            return 0.0

        avg_conf = bin_data["avg_confidence"]
        actual_accuracy = bin_data["accuracy"]

        # Offset = accuracy - confidence (если accuracy < confidence, offset отрицательный)
        offset = actual_accuracy - avg_conf

        # Ограничиваем offset [-0.15, 0.15]
        return max(-0.15, min(0.15, offset))

    def _update_factors(self) -> None:
        """Обновить кэшированные факторы."""
        try:
            analysis = self.logger.analyze_errors(min_samples=self.min_samples)
            self._calibration_data = {
                k: v["accuracy"] - v["avg_confidence"]
                for k, v in analysis.calibration_by_bin.items()
                if v["count"] >= self.min_samples
            }
            logger.debug(f"Updated calibration data: {self._calibration_data}")
        except Exception as e:
            logger.warning(f"Failed to update calibration factors: {e}")

    def get_expected_outcome(
        self,
        adjusted_confidence: float,
        regime_trend: int,
        regime_volatility: int,
    ) -> dict[str, float]:
        """
        Получить ожидаемый исход на основе adjusted confidence и режима.
        
        Returns:
            {
                "expected_win_rate": float,
                "expected_move": float,  # Средний % движения
                "risk_level": float,     # 0-1, где 1 = высокий риск
            }
        """
        # Получаем историческую статистику
        perf = self.logger.get_performance_by_context(
            regime_trend=regime_trend,
            regime_volatility=regime_volatility,
            min_samples=self.min_samples,
        )

        # Win rate на основе adjusted confidence
        # Идея: adjusted confidence ≈ probability of success
        expected_wr = adjusted_confidence

        # Корректируем на историю если есть данные
        if perf["sample_size"] >= self.min_samples:
            # Взвешенное среднее между confidence и historical WR
            weight = min(perf["sample_size"] / 100, 0.5)  # Max 50% веса на историю
            expected_wr = adjusted_confidence * (1 - weight) + perf["win_rate"] * weight

        # Expected move (средний P&L)
        expected_move = perf.get("avg_pnl", 0.0) if perf["sample_size"] >= self.min_samples else 0.0

        # Risk level на основе волатильности и неопределённости
        base_risk = 0.5

        if regime_volatility == 1:  # HIGH
            base_risk += 0.25
        elif regime_volatility == -1:  # LOW
            base_risk -= 0.15

        # Чем ниже confidence, тем выше риск
        confidence_risk = (1 - adjusted_confidence) * 0.3

        risk_level = min(1.0, base_risk + confidence_risk)

        return {
            "expected_win_rate": expected_wr,
            "expected_move": expected_move,
            "risk_level": risk_level,
        }


# Singleton instance
_confidence_adjuster: ConfidenceAdjuster | None = None


def get_confidence_adjuster() -> ConfidenceAdjuster:
    """Получить singleton корректора confidence."""
    global _confidence_adjuster
    if _confidence_adjuster is None:
        _confidence_adjuster = ConfidenceAdjuster()
    return _confidence_adjuster


