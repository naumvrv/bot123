"""
Market Regime Gate контракты.

MarketRegimeDecision — решение о допуске к торговле.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.config import RegimeTrend, RegimeVolatility


class RegimeBlockReason(str, Enum):
    """Причины блокировки торговли по режиму."""
    
    NO_TREND = "no_trend"  # Нет тренда (RANGE)
    HIGH_VOLATILITY = "high_volatility"  # Слишком высокая волатильность
    TRANSITION = "transition"  # Смена режима
    RANGE_HIGH_VOL = "range_high_vol"  # Флэт + высокая волатильность
    BAD_STRUCTURE = "bad_structure"  # Плохая структура рынка (узкий range, нет HH/HL, неконсистентный объём)
    INSUFFICIENT_DATA = "insufficient_data"  # Недостаточно данных


@dataclass(frozen=True)
class MarketRegimeDecision:
    """
    Решение MarketRegimeGate.
    
    Отвечает на вопрос: ИМЕЕТ ЛИ СМЫСЛ ТОРГОВАТЬ СЕЙЧАС ВООБЩЕ?
    
    Если allowed=False → ML не вызывается, сигналы не генерируются.
    """
    
    # Главный флаг
    allowed: bool
    
    # Причины блокировки (если allowed=False)
    block_reasons: list[RegimeBlockReason] = field(default_factory=list)
    
    # Детали режима (для логирования/UX)
    trend: "RegimeTrend | None" = None
    volatility: "RegimeVolatility | None" = None
    trend_strength: float = 0.0
    
    # Дополнительные флаги
    is_transition: bool = False  # Смена режима
    
    # Ограничения (если allowed=True, но с условиями)
    spot_only: bool = False  # Только спот (без фьючерсов)
    reduced_size: bool = False  # Уменьшенный размер позиции
    
    def get_block_reasons_text(self) -> list[str]:
        """Получить причины блокировки в виде текста для UX."""
        reason_texts = {
            RegimeBlockReason.NO_TREND: "Рынок во флэте (нет тренда)",
            RegimeBlockReason.HIGH_VOLATILITY: "Слишком высокая волатильность",
            RegimeBlockReason.TRANSITION: "Смена режима рынка",
            RegimeBlockReason.RANGE_HIGH_VOL: "Флэт + высокая волатильность (опасно)",
            RegimeBlockReason.BAD_STRUCTURE: "Плохая структура рынка (узкий range, нет HH/HL, неконсистентный объём)",
            RegimeBlockReason.INSUFFICIENT_DATA: "Недостаточно данных для анализа",
        }
        return [reason_texts.get(r, str(r)) for r in self.block_reasons]
    
    def to_dict(self) -> dict:
        """Преобразовать в словарь."""
        return {
            "allowed": self.allowed,
            "block_reasons": [r.value for r in self.block_reasons],
            "trend": self.trend.value if self.trend else None,
            "volatility": self.volatility.value if self.volatility else None,
            "trend_strength": self.trend_strength,
            "is_transition": self.is_transition,
            "spot_only": self.spot_only,
            "reduced_size": self.reduced_size,
        }
    
    @classmethod
    def allow(
        cls,
        trend: "RegimeTrend",
        volatility: "RegimeVolatility",
        trend_strength: float = 0.0,
        spot_only: bool = False,
        reduced_size: bool = False,
    ) -> "MarketRegimeDecision":
        """Создать решение ALLOW."""
        return cls(
            allowed=True,
            trend=trend,
            volatility=volatility,
            trend_strength=trend_strength,
            spot_only=spot_only,
            reduced_size=reduced_size,
        )
    
    @classmethod
    def block(
        cls,
        reasons: list[RegimeBlockReason],
        trend: "RegimeTrend | None" = None,
        volatility: "RegimeVolatility | None" = None,
        is_transition: bool = False,
    ) -> "MarketRegimeDecision":
        """Создать решение BLOCK."""
        return cls(
            allowed=False,
            block_reasons=reasons,
            trend=trend,
            volatility=volatility,
            is_transition=is_transition,
        )

