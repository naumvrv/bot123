"""
Анализатор смещения BUY/SELL для контроля качества модели.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from src.config import RegimeTrend, RegimeVolatility, SignalDirection
from src.storage.models import Signal


class BiasAnalyzer:
    """Анализатор смещения BUY/SELL и метрик по направлениям."""

    @staticmethod
    def calculate_buy_sell_ratio(signals: list[Signal]) -> float:
        """
        Рассчитать соотношение BUY/SELL.
        
        Args:
            signals: список сигналов
            
        Returns:
            соотношение BUY/SELL (если 1.0 - равное количество)
        """
        buy_count = sum(1 for s in signals if s.direction == SignalDirection.BUY)
        sell_count = sum(1 for s in signals if s.direction == SignalDirection.SELL)

        if sell_count == 0:
            return float("inf") if buy_count > 0 else 0.0

        return buy_count / sell_count

    @staticmethod
    def calculate_win_rate_by_direction(signals: list[Signal]) -> dict[str, float]:
        """
        Рассчитать win rate по направлениям.
        
        Args:
            signals: список сигналов с outcome
            
        Returns:
            словарь {"BUY": win_rate, "SELL": win_rate}
        """
        buy_tp = sum(
            1 for s in signals
            if s.direction == SignalDirection.BUY and s.outcome == "tp"
        )
        buy_sl = sum(
            1 for s in signals
            if s.direction == SignalDirection.BUY and s.outcome == "sl"
        )
        sell_tp = sum(
            1 for s in signals
            if s.direction == SignalDirection.SELL and s.outcome == "tp"
        )
        sell_sl = sum(
            1 for s in signals
            if s.direction == SignalDirection.SELL and s.outcome == "sl"
        )

        buy_total = buy_tp + buy_sl
        sell_total = sell_tp + sell_sl

        result: dict[str, float] = {}
        if buy_total > 0:
            result["BUY"] = buy_tp / buy_total
        if sell_total > 0:
            result["SELL"] = sell_tp / sell_total

        return result

    @staticmethod
    def calculate_confusion_matrix_by_regime(signals: list[Signal]) -> dict[str, Any]:
        """
        Рассчитать confusion matrix по режимам рынка.
        
        Args:
            signals: список сигналов с outcome
            
        Returns:
            словарь с матрицами по режимам
        """
        matrix_by_regime: dict[str, dict[str, int]] = defaultdict(
            lambda: {"tp": 0, "sl": 0, "expired": 0}
        )

        for signal in signals:
            if not signal.outcome:
                continue

            regime_key = f"{signal.regime_trend.value}_{signal.regime_volatility.value}"
            matrix_by_regime[regime_key][signal.outcome] += 1

        # Преобразуем в обычный dict и добавляем win rate
        result: dict[str, Any] = {}
        for regime_key, counts in matrix_by_regime.items():
            total = counts["tp"] + counts["sl"]
            win_rate = counts["tp"] / total if total > 0 else 0.0

            result[regime_key] = {
                **counts,
                "win_rate": win_rate,
                "total": total,
            }

        return result



