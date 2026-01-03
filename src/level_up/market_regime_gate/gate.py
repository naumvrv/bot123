"""
MarketRegimeGate — жёсткий фильтр режима рынка.

Если allowed=false → НИЧЕГО ДАЛЬШЕ НЕ ВЫЗЫВАЕТСЯ.
ML не запускается, сигналы не генерируются.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from src.config import RegimeTrend, RegimeVolatility, get_logger, get_settings
from src.level_up.market_regime_gate.contracts import (
    MarketRegimeDecision,
    RegimeBlockReason,
)

if TYPE_CHECKING:
    from src.analysis.contracts import RegimeSnapshot
    from src.level_up.data_snapshot.contracts import MarketSnapshot

logger = get_logger(__name__)


@dataclass
class MarketRegimeGateConfig:
    """Конфигурация MarketRegimeGate."""
    
    # Фильтр тренда
    block_range: bool = True  # Блокировать RANGE
    block_range_futures_only: bool = True  # RANGE блокирует только фьючерсы
    
    # Фильтр волатильности
    block_high_volatility: bool = True  # Блокировать HIGH volatility
    high_volatility_spot_only: bool = True  # HIGH vol = только спот
    
    # Фильтр перехода (transition)
    block_transition: bool = False  # По умолчанию выключен
    
    # Комбинированные правила
    block_range_high_vol: bool = True  # RANGE + HIGH_VOL = абсолютный запрет
    
    @classmethod
    def from_settings(cls) -> "MarketRegimeGateConfig":
        """Создать из настроек приложения."""
        settings = get_settings()
        return cls(
            block_transition=settings.level_up_transition_filter_enabled,
        )


class MarketRegimeGate:
    """
    Жёсткий фильтр режима рынка.
    
    Проверяет:
    1. Trend Filter (RANGE → block для фьючерсов)
    2. Volatility Filter (HIGH → block или spot_only)
    3. Transition Filter (смена режима → block)
    4. Комбинация RANGE + HIGH_VOL → абсолютный запрет
    """
    
    def __init__(self, config: MarketRegimeGateConfig | None = None) -> None:
        self.config = config or MarketRegimeGateConfig.from_settings()
        self._transition_filter = None
        self._structure_filter = None
        
        if self.config.block_transition:
            from src.level_up.market_regime_gate.transition_filter import TransitionFilter
            self._transition_filter = TransitionFilter()
        
        # Structure Filter всегда доступен (но можно выключить через конфиг позже)
        from src.level_up.market_regime_gate.structure_filter import StructureFilter
        self._structure_filter = StructureFilter()
    
    def evaluate(
        self,
        regime: "RegimeSnapshot",
        is_futures: bool = False,
    ) -> MarketRegimeDecision:
        """
        Оценить режим рынка и принять решение.
        
        Args:
            regime: снапшот режима рынка
            is_futures: это фьючерсы?
            
        Returns:
            MarketRegimeDecision с allowed=True/False
        """
        block_reasons: list[RegimeBlockReason] = []
        spot_only = False
        reduced_size = False
        
        trend = regime.trend
        volatility = regime.volatility
        trend_strength = regime.trend_strength
        
        # 1. Проверка RANGE + HIGH_VOL (абсолютный запрет)
        if (
            self.config.block_range_high_vol
            and trend == RegimeTrend.RANGE
            and volatility == RegimeVolatility.HIGH
        ):
            logger.debug(
                "MarketRegimeGate: BLOCK - RANGE + HIGH_VOL combination"
            )
            return MarketRegimeDecision.block(
                reasons=[RegimeBlockReason.RANGE_HIGH_VOL],
                trend=trend,
                volatility=volatility,
            )
        
        # 2. Проверка тренда (RANGE)
        if self.config.block_range and trend == RegimeTrend.RANGE:
            if self.config.block_range_futures_only:
                # RANGE блокирует только фьючерсы
                if is_futures:
                    block_reasons.append(RegimeBlockReason.NO_TREND)
                    logger.debug(
                        "MarketRegimeGate: BLOCK - RANGE for futures"
                    )
                else:
                    # Для спота — только ограничение размера
                    reduced_size = True
                    logger.debug(
                        "MarketRegimeGate: ALLOW with reduced_size - RANGE for spot"
                    )
            else:
                # RANGE блокирует всё
                block_reasons.append(RegimeBlockReason.NO_TREND)
        
        # 3. Проверка волатильности (HIGH)
        if self.config.block_high_volatility and volatility == RegimeVolatility.HIGH:
            if self.config.high_volatility_spot_only:
                # HIGH vol = только спот
                spot_only = True
                if is_futures:
                    block_reasons.append(RegimeBlockReason.HIGH_VOLATILITY)
                    logger.debug(
                        "MarketRegimeGate: BLOCK - HIGH volatility for futures"
                    )
                else:
                    logger.debug(
                        "MarketRegimeGate: ALLOW spot_only - HIGH volatility"
                    )
            else:
                # HIGH vol блокирует всё
                block_reasons.append(RegimeBlockReason.HIGH_VOLATILITY)
        
        # 4. Проверка перехода (transition)
        # Вызывается из evaluate_snapshot, где есть ohlcv_df
        
        # Формируем решение
        if block_reasons:
            return MarketRegimeDecision.block(
                reasons=block_reasons,
                trend=trend,
                volatility=volatility,
            )
        
        return MarketRegimeDecision.allow(
            trend=trend,
            volatility=volatility,
            trend_strength=trend_strength,
            spot_only=spot_only,
            reduced_size=reduced_size,
        )
    
    def evaluate_snapshot(
        self,
        snapshot: "MarketSnapshot",
    ) -> MarketRegimeDecision:
        """
        Оценить MarketSnapshot и принять решение.
        
        Args:
            snapshot: полный срез рынка
            
        Returns:
            MarketRegimeDecision
        """
        from src.config import MarketType
        
        if not snapshot.has_regime or snapshot.regime_snapshot is None:
            logger.warning(
                f"MarketRegimeGate: no regime data for {snapshot.symbol}"
            )
            return MarketRegimeDecision.block(
                reasons=[RegimeBlockReason.INSUFFICIENT_DATA],
            )
        
        is_futures = snapshot.market_type in (
            MarketType.USDT_M,
            MarketType.COIN_M,
            MarketType.PERPETUAL,
        )
        
        # Базовая оценка по RegimeSnapshot
        decision = self.evaluate(snapshot.regime_snapshot, is_futures=is_futures)
        
        # Если уже заблокировано — возвращаем сразу
        if not decision.allowed:
            return decision
        
        # 4. Проверка Transition Filter (если включён)
        if self.config.block_transition and self._transition_filter is not None:
            ohlcv = snapshot.ohlcv_df
            if ohlcv is not None and len(ohlcv) >= 50:
                transition_result = self._transition_filter.evaluate(ohlcv)
                
                if transition_result.is_transition:
                    logger.debug(
                        f"MarketRegimeGate: BLOCK - TRANSITION detected for {snapshot.symbol}"
                        f" ({', '.join(transition_result.reasons)})"
                    )
                    return MarketRegimeDecision.block(
                        reasons=[RegimeBlockReason.TRANSITION],
                        trend=decision.trend,
                        volatility=decision.volatility,
                    )
        
        # 5. Проверка Structure Filter
        if self._structure_filter is not None:
            structure_result = self._structure_filter.evaluate(snapshot)
            
            if not structure_result.is_good_structure:
                logger.debug(
                    f"MarketRegimeGate: BLOCK - BAD_STRUCTURE detected for {snapshot.symbol}"
                    f" ({', '.join(structure_result.reasons)})"
                )
                return MarketRegimeDecision.block(
                    reasons=[RegimeBlockReason.BAD_STRUCTURE],
                    trend=decision.trend,
                    volatility=decision.volatility,
                )
        
        return decision

