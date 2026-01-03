"""
TransitionFilter — детектор смены режима рынка.

По ТЗ, TransitionFilter — "самый важный" фильтр,
т.к. "убивает больше депозитов, чем всё остальное".

Признаки TRANSITION:
- Резкий рост ATR percentile
- "Слом" EMA50/200 (пересечение)
- Spike объёма
- Смена тренда < N свечей назад

TRANSITION → ЗАПРЕТ ТОРГОВЛИ (жёсткий).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pandas as pd

from src.config import get_logger

if TYPE_CHECKING:
    pass

logger = get_logger(__name__)


@dataclass
class TransitionFilterConfig:
    """Конфигурация TransitionFilter."""
    
    # Порог ATR spike (резкий рост волатильности)
    atr_spike_threshold: float = 1.5  # ATR > 1.5 * ATR_ma
    atr_lookback: int = 5  # Сколько свечей назад смотреть для сравнения
    
    # Порог пересечения EMA (смена тренда)
    ema_cross_lookback: int = 5  # Если EMA пересеклись за последние N свечей → TRANSITION
    
    # Порог spike объёма
    volume_spike_threshold: float = 2.0  # Volume > 2.0 * Volume_ma
    volume_ma_period: int = 20
    
    # Комбинированное правило: минимум 2 из 3 признаков
    require_multiple_signals: bool = True
    min_signals_for_transition: int = 2
    
    @classmethod
    def default(cls) -> "TransitionFilterConfig":
        """Дефолтная конфигурация."""
        return cls()


@dataclass
class TransitionFilterResult:
    """Результат TransitionFilter."""
    
    is_transition: bool
    reasons: list[str]
    
    # Детали для логов
    atr_spike_detected: bool = False
    ema_cross_detected: bool = False
    volume_spike_detected: bool = False
    signals_count: int = 0


class TransitionFilter:
    """
    Детектор смены режима рынка.
    
    Простой, объяснимый, без ML.
    """
    
    def __init__(self, config: TransitionFilterConfig | None = None) -> None:
        self.config = config or TransitionFilterConfig.default()
    
    def evaluate(self, df: pd.DataFrame) -> TransitionFilterResult:
        """
        Оценить наличие transition.
        
        Args:
            df: DataFrame с OHLCV данными (минимум 50 строк)
            
        Returns:
            TransitionFilterResult
        """
        if df is None or len(df) < 50:
            return TransitionFilterResult(
                is_transition=False,
                reasons=["Insufficient data for transition detection"],
            )
        
        reasons: list[str] = []
        signals_count = 0
        
        atr_spike = False
        ema_cross = False
        volume_spike = False
        
        try:
            # 1. ATR Spike Detection
            atr_spike = self._detect_atr_spike(df)
            if atr_spike:
                signals_count += 1
                reasons.append("Резкий рост волатильности (ATR spike)")
            
            # 2. EMA Cross Detection
            ema_cross = self._detect_ema_cross(df)
            if ema_cross:
                signals_count += 1
                reasons.append("Пересечение EMA50/200 (смена тренда)")
            
            # 3. Volume Spike Detection
            volume_spike = self._detect_volume_spike(df)
            if volume_spike:
                signals_count += 1
                reasons.append("Spike объёма")
        
        except Exception as e:
            logger.debug(f"TransitionFilter error: {e}")
            return TransitionFilterResult(
                is_transition=False,
                reasons=[f"Error: {e}"],
            )
        
        # Определяем, есть ли transition
        if self.config.require_multiple_signals:
            is_transition = signals_count >= self.config.min_signals_for_transition
        else:
            is_transition = signals_count > 0
        
        return TransitionFilterResult(
            is_transition=is_transition,
            reasons=reasons,
            atr_spike_detected=atr_spike,
            ema_cross_detected=ema_cross,
            volume_spike_detected=volume_spike,
            signals_count=signals_count,
        )
    
    def _detect_atr_spike(self, df: pd.DataFrame) -> bool:
        """Обнаружить резкий рост ATR."""
        if "high" not in df.columns or "low" not in df.columns or "close" not in df.columns:
            return False
        
        # Расчёт ATR
        high = df["high"]
        low = df["low"]
        close = df["close"]
        
        tr = pd.concat([
            high - low,
            (high - close.shift(1)).abs(),
            (low - close.shift(1)).abs(),
        ], axis=1).max(axis=1)
        
        atr = tr.rolling(14).mean()
        atr_ma = atr.rolling(self.config.atr_lookback).mean()
        
        if atr_ma.iloc[-1] == 0 or pd.isna(atr_ma.iloc[-1]):
            return False
        
        current_atr = atr.iloc[-1]
        atr_ma_value = atr_ma.iloc[-1]
        
        return current_atr > atr_ma_value * self.config.atr_spike_threshold
    
    def _detect_ema_cross(self, df: pd.DataFrame) -> bool:
        """Обнаружить пересечение EMA50/200 за последние N свечей."""
        if "close" not in df.columns:
            return False
        
        close = df["close"]
        
        ema50 = close.ewm(span=50, adjust=False).mean()
        ema200 = close.ewm(span=200, adjust=False).mean()
        
        # Проверяем, было ли пересечение за последние N свечей
        lookback = self.config.ema_cross_lookback
        
        if len(ema50) < lookback + 1:
            return False
        
        # Сравниваем знаки разницы EMA50 - EMA200
        diff = ema50 - ema200
        recent_diff = diff.iloc[-lookback:]
        
        # Если знак менялся → было пересечение
        signs = (recent_diff > 0).astype(int)
        sign_changes = signs.diff().abs().sum()
        
        return sign_changes > 0
    
    def _detect_volume_spike(self, df: pd.DataFrame) -> bool:
        """Обнаружить spike объёма."""
        if "volume" not in df.columns:
            return False
        
        volume = df["volume"]
        
        volume_ma = volume.rolling(self.config.volume_ma_period).mean()
        
        if volume_ma.iloc[-1] == 0 or pd.isna(volume_ma.iloc[-1]):
            return False
        
        current_volume = volume.iloc[-1]
        volume_ma_value = volume_ma.iloc[-1]
        
        return current_volume > volume_ma_value * self.config.volume_spike_threshold

