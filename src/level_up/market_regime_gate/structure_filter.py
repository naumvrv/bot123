"""
StructureFilter — детектор качества структуры рынка.

По ТЗ из 02_market_regime.md:
- Range width (ширина диапазона)
- HH/HL структура (через detect_higher_highs_lows)
- Volume consistency (консистентность объёма)

Плохая структура (слишком узкий range, отсутствие HH/HL, неконсистентный объём)
→ может блокировать или ограничивать торговлю.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pandas as pd

from src.analysis.indicators.core import detect_higher_highs_lows
from src.config import get_logger

if TYPE_CHECKING:
    from src.level_up.data_snapshot.contracts import MarketSnapshot

logger = get_logger(__name__)


@dataclass
class StructureFilterConfig:
    """Конфигурация StructureFilter."""
    
    # Порог ширины диапазона (range width)
    # Если range слишком узкий (< threshold от ATR) → плохая структура
    min_range_atr_ratio: float = 1.0  # Range width должен быть >= 1.0 * ATR
    range_lookback: int = 20  # За сколько свечей считать range
    
    # Порог консистентности объёма
    # Если объём слишком нестабилен (CV > threshold) → плохая структура
    max_volume_cv: float = 0.8  # Coefficient of Variation (std/mean) <= 0.8
    volume_lookback: int = 20
    
    # Требование HH/HL структуры
    require_hh_hl: bool = True  # Требуется наличие HH/HL структуры
    hh_hl_lookback: int = 5  # Период для detect_higher_highs_lows
    
    # Комбинированное правило: блокировать если хотя бы 2 из 3 плохие
    require_multiple_signals: bool = True
    min_bad_signals_for_block: int = 2
    
    @classmethod
    def default(cls) -> "StructureFilterConfig":
        """Дефолтная конфигурация."""
        return cls()


@dataclass
class StructureFilterResult:
    """Результат StructureFilter."""
    
    is_good_structure: bool  # True = хорошая структура, False = плохая
    reasons: list[str]
    
    # Детали для логов
    range_too_narrow: bool = False
    no_hh_hl_structure: bool = False
    volume_inconsistent: bool = False
    bad_signals_count: int = 0
    
    # Метрики (для анализа)
    range_width_atr_ratio: float = 0.0
    volume_cv: float = 0.0
    hh_hl_flag: int = 0


class StructureFilter:
    """
    Детектор качества структуры рынка.
    
    Простой, объяснимый, без ML.
    """
    
    def __init__(self, config: StructureFilterConfig | None = None) -> None:
        self.config = config or StructureFilterConfig.default()
    
    def evaluate(self, snapshot: "MarketSnapshot") -> StructureFilterResult:
        """
        Оценить качество структуры рынка.
        
        Args:
            snapshot: MarketSnapshot с OHLCV данными
            
        Returns:
            StructureFilterResult
        """
        if snapshot.ohlcv_df is None or len(snapshot.ohlcv_df) < max(
            self.config.range_lookback,
            self.config.volume_lookback,
            self.config.hh_hl_lookback + 5,
        ):
            # Недостаточно данных
            logger.debug(f"StructureFilter: insufficient data for {snapshot.symbol}")
            return StructureFilterResult(
                is_good_structure=True,  # По умолчанию разрешаем
                reasons=["insufficient_data"],
            )
        
        df = snapshot.ohlcv_df.copy()
        
        # 1. Range width (ширина диапазона)
        range_too_narrow, range_width_atr_ratio = self._check_range_width(df)
        
        # 2. HH/HL структура
        no_hh_hl_structure, hh_hl_flag = self._check_hh_hl_structure(df)
        
        # 3. Volume consistency
        volume_inconsistent, volume_cv = self._check_volume_consistency(df)
        
        # Подсчитываем плохие сигналы
        bad_signals = [
            range_too_narrow,
            no_hh_hl_structure,
            volume_inconsistent,
        ]
        bad_signals_count = sum(bad_signals)
        
        # Принимаем решение
        reasons: list[str] = []
        if range_too_narrow:
            reasons.append("range_too_narrow")
        if no_hh_hl_structure:
            reasons.append("no_hh_hl_structure")
        if volume_inconsistent:
            reasons.append("volume_inconsistent")
        
        if self.config.require_multiple_signals:
            # Блокируем только если >= min_bad_signals_for_block плохих сигналов
            is_good_structure = bad_signals_count < self.config.min_bad_signals_for_block
        else:
            # Блокируем если хотя бы один плохой
            is_good_structure = bad_signals_count == 0
        
        if not is_good_structure:
            logger.debug(
                f"StructureFilter: bad structure for {snapshot.symbol}: "
                f"range_narrow={range_too_narrow}, no_hh_hl={no_hh_hl_structure}, "
                f"vol_inconsistent={volume_inconsistent}"
            )
        
        return StructureFilterResult(
            is_good_structure=is_good_structure,
            reasons=reasons,
            range_too_narrow=range_too_narrow,
            no_hh_hl_structure=no_hh_hl_structure,
            volume_inconsistent=volume_inconsistent,
            bad_signals_count=bad_signals_count,
            range_width_atr_ratio=range_width_atr_ratio,
            volume_cv=volume_cv,
            hh_hl_flag=hh_hl_flag,
        )
    
    def _check_range_width(self, df: pd.DataFrame) -> tuple[bool, float]:
        """
        Проверить ширину диапазона.
        
        Returns:
            (is_too_narrow, range_width_atr_ratio)
        """
        if len(df) < self.config.range_lookback:
            return (False, 0.0)
        
        # Берём последние N свечей
        recent = df.tail(self.config.range_lookback)
        
        # Range width = (max high - min low) за период
        range_width = recent["high"].max() - recent["low"].min()
        
        # ATR за тот же период (если есть в данных)
        if "atr" in df.columns:
            atr_avg = recent["atr"].mean()
        else:
            # Простой ATR approximation: средняя волатильность
            atr_avg = (recent["high"] - recent["low"]).mean()
        
        if atr_avg == 0:
            return (False, 0.0)
        
        range_width_atr_ratio = range_width / atr_avg
        
        is_too_narrow = range_width_atr_ratio < self.config.min_range_atr_ratio
        
        return (is_too_narrow, range_width_atr_ratio)
    
    def _check_hh_hl_structure(self, df: pd.DataFrame) -> tuple[bool, int]:
        """
        Проверить наличие HH/HL структуры.
        
        Returns:
            (has_no_structure, hh_hl_flag)
        """
        if len(df) < self.config.hh_hl_lookback + 5:
            return (False, 0)
        
        # Используем detect_higher_highs_lows
        hh_hl_series = detect_higher_highs_lows(
            df["high"],
            df["low"],
            lookback=self.config.hh_hl_lookback,
        )
        
        # Берём последнее значение
        hh_hl_flag = int(hh_hl_series.iloc[-1]) if len(hh_hl_series) > 0 else 0
        
        # Если require_hh_hl=True, то отсутствие структуры (flag == 0) = плохо
        has_no_structure = self.config.require_hh_hl and (hh_hl_flag == 0)
        
        return (has_no_structure, hh_hl_flag)
    
    def _check_volume_consistency(self, df: pd.DataFrame) -> tuple[bool, float]:
        """
        Проверить консистентность объёма.
        
        Returns:
            (is_inconsistent, volume_cv)
        """
        if len(df) < self.config.volume_lookback:
            return (False, 0.0)
        
        # Берём последние N свечей
        recent_volume = df.tail(self.config.volume_lookback)["volume"]
        
        if recent_volume.mean() == 0:
            return (False, 0.0)
        
        # Coefficient of Variation = std / mean
        volume_cv = recent_volume.std() / recent_volume.mean()
        
        is_inconsistent = volume_cv > self.config.max_volume_cv
        
        return (is_inconsistent, volume_cv)

