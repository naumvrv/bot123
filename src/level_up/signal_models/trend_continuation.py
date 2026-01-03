"""
TrendContinuationAdapter — адаптер текущей ML модели.

Оборачивает существующий SignalGenerator как SignalModel
в соответствии с новой архитектурой.

НЕ ПЕРЕПИСЫВАЕТ ML — только адаптирует интерфейс.
"""
from __future__ import annotations

import time
from typing import TYPE_CHECKING

from src.config import RegimeTrend, RegimeVolatility, get_logger

from src.level_up.signal_models.protocols import SignalModelProtocol, SignalModelResult

if TYPE_CHECKING:
    from src.level_up.data_snapshot.contracts import MarketSnapshot
    from src.signals.generator.signal_generator import SignalGenerator
    from src.signals.generator.async_generator import AsyncSignalGenerator

logger = get_logger(__name__)


class TrendContinuationAdapter:
    """
    Адаптер текущего ML как TrendContinuation SignalModel.
    
    Условия активации (по ТЗ):
    - MarketRegime.trend == UP or DOWN
    - MarketRegime.volatility == LOW or NORMAL (не HIGH)
    - MarketRegime.transition == NO (пока не реализовано)
    
    Использует существующий SignalGenerator или AsyncSignalGenerator
    без изменения их логики.
    """
    
    MODEL_ID = "trend_continuation"
    
    def __init__(
        self,
        sync_generator: "SignalGenerator | None" = None,
        async_generator: "AsyncSignalGenerator | None" = None,
        enabled: bool = True,
    ) -> None:
        """
        Инициализировать адаптер.
        
        Args:
            sync_generator: синхронный генератор сигналов
            async_generator: асинхронный генератор (предпочтительно)
            enabled: включена ли модель
        """
        self._sync_generator = sync_generator
        self._async_generator = async_generator
        self._enabled = enabled
    
    @property
    def model_id(self) -> str:
        """Идентификатор модели."""
        return self.MODEL_ID
    
    @property
    def is_enabled(self) -> bool:
        """Включена ли модель."""
        return self._enabled
    
    def should_activate(self, snapshot: "MarketSnapshot") -> bool:
        """
        Проверить условия активации TrendContinuation.
        
        Условия:
        1. trend == UP or DOWN (не RANGE)
        2. volatility != HIGH
        3. Есть features для ML
        """
        if not self._enabled:
            return False
        
        if not snapshot.has_regime or snapshot.regime_snapshot is None:
            return False
        
        if not snapshot.has_features:
            return False
        
        regime = snapshot.regime_snapshot
        
        # Проверка тренда
        if regime.trend == RegimeTrend.RANGE:
            logger.debug(
                f"TrendContinuation: skip {snapshot.symbol} - RANGE"
            )
            return False
        
        # Проверка волатильности
        if regime.volatility == RegimeVolatility.HIGH:
            logger.debug(
                f"TrendContinuation: skip {snapshot.symbol} - HIGH volatility"
            )
            return False
        
        return True
    
    async def predict(self, snapshot: "MarketSnapshot") -> SignalModelResult:
        """
        Сгенерировать сигнал с помощью текущего ML.
        
        Args:
            snapshot: срез рынка
            
        Returns:
            SignalModelResult
        """
        start_time = time.perf_counter()
        
        # Проверка условий активации
        if not self.should_activate(snapshot):
            return SignalModelResult.hold(
                reason="Conditions not met for TrendContinuation",
                model_id=self.MODEL_ID,
            )
        
        # Проверка наличия генератора
        if self._async_generator is None and self._sync_generator is None:
            return SignalModelResult.error_result(
                error="No generator available",
                model_id=self.MODEL_ID,
            )
        
        try:
            # Используем async генератор если доступен
            if self._async_generator is not None:
                result = await self._async_generator.generate(
                    df=snapshot.ohlcv_df,
                    features=snapshot.features_snapshot,
                    symbol=snapshot.symbol,
                    exchange=snapshot.exchange,
                    market_type=snapshot.market_type,
                    timeframe=snapshot.timeframe,
                )
                
                inference_time = (time.perf_counter() - start_time) * 1000
                
                if result.error:
                    return SignalModelResult.error_result(
                        error=result.error,
                        model_id=self.MODEL_ID,
                    )
                
                if result.candidate is None:
                    return SignalModelResult.hold(
                        reason="ML returned HOLD or low confidence",
                        model_id=self.MODEL_ID,
                    )
                
                return SignalModelResult.signal(
                    candidate=result.candidate,
                    model_id=self.MODEL_ID,
                    model_version=result.candidate.model_version,
                    inference_time_ms=result.inference_time_ms or inference_time,
                )
            
            # Fallback на sync генератор
            if self._sync_generator is not None:
                import asyncio
                
                candidate = await asyncio.to_thread(
                    self._sync_generator.generate,
                    df=snapshot.ohlcv_df,
                    features=snapshot.features_snapshot,
                    symbol=snapshot.symbol,
                    exchange=snapshot.exchange,
                    market_type=snapshot.market_type,
                    timeframe=snapshot.timeframe,
                )
                
                inference_time = (time.perf_counter() - start_time) * 1000
                
                if candidate is None:
                    return SignalModelResult.hold(
                        reason="ML returned HOLD or low confidence",
                        model_id=self.MODEL_ID,
                    )
                
                return SignalModelResult.signal(
                    candidate=candidate,
                    model_id=self.MODEL_ID,
                    model_version=candidate.model_version,
                    inference_time_ms=inference_time,
                )
            
            return SignalModelResult.error_result(
                error="No generator configured",
                model_id=self.MODEL_ID,
            )
        
        except Exception as e:
            logger.error(f"TrendContinuation error for {snapshot.symbol}: {e}")
            return SignalModelResult.error_result(
                error=str(e),
                model_id=self.MODEL_ID,
            )

