"""
Определение рыночного режима.

Уровень 1 аналитической модели по ТЗ:
- Trend Up / Trend Down / Range
- High Volatility / Low Volatility

Инструменты:
- EMA 200
- ADX
- ATR percentile
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from src.analysis.indicators.core import (
    calculate_adx,
    calculate_atr,
    calculate_ema,
    calculate_percentile,
)
from src.config import (
    IndicatorConfig,
    RegimeTrend,
    RegimeVolatility,
    get_logger,
    get_settings,
)

logger = get_logger(__name__)


@dataclass
class Regime:
    """Рыночный режим."""

    trend: RegimeTrend
    volatility: RegimeVolatility

    # Числовые scores для фич
    trend_score: float  # -1 to 1 (down to up)
    volatility_score: float  # 0 to 1 (low to high)
    trend_strength: float  # 0 to 1 (ADX normalized)

    def is_tradeable(self) -> bool:
        """Можно ли торговать в этом режиме."""
        # Не торгуем в range
        return self.trend != RegimeTrend.RANGE

    def to_dict(self) -> dict:
        """Преобразовать в словарь."""
        return {
            "trend": self.trend.value,
            "volatility": self.volatility.value,
            "trend_score": self.trend_score,
            "volatility_score": self.volatility_score,
            "trend_strength": self.trend_strength,
        }


class RegimeDetector:
    """Детектор рыночного режима."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.config = IndicatorConfig

    def detect(
        self,
        df: pd.DataFrame,
    ) -> Regime:
        """
        Определить режим рынка.

        Args:
            df: DataFrame с колонками: open, high, low, close, volume

        Returns:
            Regime с определённым режимом

        Raises:
            ValueError: если недостаточно данных
        """
        if len(df) < self.config.EMA_SLOW + 10:
            raise ValueError(f"Insufficient data: need {self.config.EMA_SLOW + 10}, got {len(df)}")

        # Рассчитываем индикаторы
        close = df["close"]
        high = df["high"]
        low = df["low"]

        ema50 = calculate_ema(close, self.config.EMA_FAST)
        ema200 = calculate_ema(close, self.config.EMA_SLOW)
        adx = calculate_adx(high, low, close, self.config.ADX_PERIOD)
        atr = calculate_atr(high, low, close, self.config.ATR_PERIOD)
        atr_percentile = calculate_percentile(atr, window=100)

        # Берём последние значения
        current_price = close.iloc[-1]
        current_ema50 = ema50.iloc[-1]
        current_ema200 = ema200.iloc[-1]
        current_adx = adx.iloc[-1]
        current_atr_pct = atr_percentile.iloc[-1]

        # Определяем тренд
        trend, trend_score = self._detect_trend(
            current_price, current_ema50, current_ema200, current_adx
        )

        # Определяем волатильность
        volatility, volatility_score = self._detect_volatility(current_atr_pct)

        # Trend strength (нормализованный ADX)
        trend_strength = min(current_adx / 100, 1.0) if not pd.isna(current_adx) else 0.0

        return Regime(
            trend=trend,
            volatility=volatility,
            trend_score=trend_score,
            volatility_score=volatility_score,
            trend_strength=trend_strength,
        )

    def _detect_trend(
        self,
        price: float,
        ema50: float,
        ema200: float,
        adx: float,
    ) -> tuple[RegimeTrend, float]:
        """
        Определить тренд.

        Returns:
            (RegimeTrend, score от -1 до 1)
        """
        adx_threshold = self.settings.adx_trend_threshold

        # Проверяем NaN
        if pd.isna(ema50) or pd.isna(ema200) or pd.isna(adx):
            return RegimeTrend.RANGE, 0.0

        # Сила тренда
        is_trending = adx > adx_threshold

        # Направление
        ema_ratio = ema50 / ema200 if ema200 != 0 else 1.0
        price_above_ema200 = price > ema200

        if is_trending:
            if ema_ratio > 1.0 and price_above_ema200:
                # Trend Up
                score = min((ema_ratio - 1) * 10, 1.0)  # Нормализуем
                return RegimeTrend.UP, score
            elif ema_ratio < 1.0 and not price_above_ema200:
                # Trend Down
                score = max((ema_ratio - 1) * 10, -1.0)
                return RegimeTrend.DOWN, score

        # Range
        return RegimeTrend.RANGE, 0.0

    def _detect_volatility(
        self,
        atr_percentile: float,
    ) -> tuple[RegimeVolatility, float]:
        """
        Определить волатильность.

        Returns:
            (RegimeVolatility, score от 0 до 1)
        """
        high_threshold = self.settings.atr_high_vol_percentile
        low_threshold = self.settings.atr_low_vol_percentile

        if pd.isna(atr_percentile):
            return RegimeVolatility.NORMAL, 0.5

        score = atr_percentile / 100  # Нормализуем в 0-1

        if atr_percentile > high_threshold:
            return RegimeVolatility.HIGH, score
        elif atr_percentile < low_threshold:
            return RegimeVolatility.LOW, score
        else:
            return RegimeVolatility.NORMAL, score


def detect_regime(df: pd.DataFrame) -> Regime:
    """
    Удобная функция для определения режима.

    Args:
        df: DataFrame с OHLCV данными

    Returns:
        Regime
    """
    detector = RegimeDetector()
    return detector.detect(df)

