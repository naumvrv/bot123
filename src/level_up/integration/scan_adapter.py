"""
ScanPipelineAdapter — адаптер для интеграции level_up с существующим scan pipeline.

Позволяет использовать DecisionFlow в manual_scan и watchlist_scan
без изменения существующего кода. Работает как drop-in замена.

Использование:
    adapter = ScanPipelineAdapter(collector, feature_builder, async_generator)
    result = await adapter.scan_with_decision_flow(symbol, timeframe, exchange, market_type)
    
    if result.decision.is_allowed:
        # Есть сигнал, прошедший все проверки
        signal = result.decision.signal_result.candidate
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

from src.config import Exchange, MarketType, get_logger
from src.level_up.data_snapshot.builder import MarketSnapshotBuilder
from src.level_up.decision_flow.contracts import DecisionFlowResult, DecisionStatus
from src.level_up.decision_flow.orchestrator import (
    DecisionFlowOrchestrator,
    DecisionFlowConfig,
)
from src.level_up.market_regime_gate.gate import MarketRegimeGate
from src.level_up.risk_engine.engine import RiskEngine
from src.level_up.meta_control.controller import MetaController
from src.level_up.signal_models.trend_continuation import TrendContinuationAdapter

if TYPE_CHECKING:
    from src.data.collectors.base import BaseCollector
    from src.signals.generator.async_generator import AsyncSignalGenerator
    from src.strategy.ml_engine import FeatureBuilder

logger = get_logger(__name__)


@dataclass
class ScanWithDecisionFlowResult:
    """
    Результат сканирования с DecisionFlow.
    
    Содержит:
    - decision: полный результат decision-flow
    - legacy_compatible: True если результат совместим с текущим ScanResult
    - scan_time_ms: время сканирования
    """
    
    decision: DecisionFlowResult
    legacy_compatible: bool = True
    scan_time_ms: float = 0.0
    
    @property
    def has_signal(self) -> bool:
        """Есть ли сигнал."""
        return self.decision.has_signal
    
    @property
    def is_allowed(self) -> bool:
        """Разрешён ли сигнал."""
        return self.decision.is_allowed
    
    @property
    def signal(self):
        """Получить SignalCandidate (для совместимости с текущим кодом)."""
        if self.decision.signal_result and self.decision.signal_result.candidate:
            return self.decision.signal_result.candidate
        return None
    
    @property
    def status_text(self) -> str:
        """Текстовый статус для логов."""
        return self.decision.status.value.upper()


class ScanPipelineAdapter:
    """
    Адаптер для интеграции DecisionFlow с существующим scan pipeline.
    
    Обёртывает:
    - MarketSnapshotBuilder (сбор данных)
    - MarketRegimeGate (фильтр режима)
    - TrendContinuationAdapter (обёртка над ML)
    - RiskEngine (проверки)
    - MetaControl (здоровье)
    
    Использует существующие коллекторы и генераторы.
    """
    
    def __init__(
        self,
        collector: "BaseCollector",
        feature_builder: "FeatureBuilder",
        async_generator: "AsyncSignalGenerator",
        meta_controller: MetaController | None = None,
        config: DecisionFlowConfig | None = None,
    ) -> None:
        """
        Инициализировать адаптер.
        
        Args:
            collector: коллектор данных (Binance/Bybit/OKX)
            feature_builder: построитель features
            async_generator: асинхронный генератор сигналов
            meta_controller: контроллер здоровья (опционально)
            config: конфигурация DecisionFlow
        """
        self._collector = collector
        self._feature_builder = feature_builder
        
        # Создаём компоненты level_up
        self._snapshot_builder = MarketSnapshotBuilder(
            collector=collector,
            feature_builder=feature_builder,
        )
        
        self._signal_model = TrendContinuationAdapter(
            async_generator=async_generator,
        )
        
        self._orchestrator = DecisionFlowOrchestrator(
            regime_gate=MarketRegimeGate(),
            risk_engine=RiskEngine(),
            meta_controller=meta_controller or MetaController(),
            config=config or DecisionFlowConfig.default(),
        )
    
    async def scan_with_decision_flow(
        self,
        symbol: str,
        timeframe: str,
        exchange: Exchange,
        market_type: MarketType,
    ) -> ScanWithDecisionFlowResult:
        """
        Выполнить сканирование с использованием полного DecisionFlow.
        
        Args:
            symbol: торговая пара
            timeframe: таймфрейм
            exchange: биржа
            market_type: тип рынка
            
        Returns:
            ScanWithDecisionFlowResult с результатом decision-flow
        """
        start_time = time.perf_counter()
        
        try:
            # 1. Сбор данных через MarketSnapshotBuilder
            snapshot = await self._snapshot_builder.build(
                symbol=symbol,
                timeframe=timeframe,
                exchange=exchange,
                market_type=market_type,
            )
            
            if snapshot is None:
                elapsed = (time.perf_counter() - start_time) * 1000
                logger.debug(f"ScanAdapter [{symbol}]: no snapshot (insufficient data)")
                
                return ScanWithDecisionFlowResult(
                    decision=DecisionFlowResult(
                        status=DecisionStatus.HOLD,
                        reasons=["Insufficient data"],
                        symbol=symbol,
                        timeframe=timeframe,
                    ),
                    scan_time_ms=elapsed,
                )
            
            # 2. Выполнение DecisionFlow
            decision = await self._orchestrator.run(
                snapshot=snapshot,
                signal_model=self._signal_model,
            )
            
            elapsed = (time.perf_counter() - start_time) * 1000
            decision.total_time_ms = elapsed
            
            logger.debug(
                f"ScanAdapter [{symbol}]: {decision.status.value} "
                f"in {elapsed:.1f}ms"
            )
            
            return ScanWithDecisionFlowResult(
                decision=decision,
                scan_time_ms=elapsed,
            )
        
        except Exception as e:
            elapsed = (time.perf_counter() - start_time) * 1000
            logger.error(f"ScanAdapter [{symbol}]: error - {e}")
            
            return ScanWithDecisionFlowResult(
                decision=DecisionFlowResult(
                    status=DecisionStatus.ERROR,
                    reasons=[str(e)],
                    symbol=symbol,
                    timeframe=timeframe,
                ),
                scan_time_ms=elapsed,
            )
    
    async def scan_batch(
        self,
        symbols: list[str],
        timeframe: str,
        exchange: Exchange,
        market_type: MarketType,
        max_concurrency: int = 5,
    ) -> list[ScanWithDecisionFlowResult]:
        """
        Сканирование нескольких символов.
        
        Args:
            symbols: список торговых пар
            timeframe: таймфрейм
            exchange: биржа
            market_type: тип рынка
            max_concurrency: максимальная параллельность
            
        Returns:
            Список результатов
        """
        import asyncio
        
        semaphore = asyncio.Semaphore(max_concurrency)
        
        async def scan_with_semaphore(symbol: str) -> ScanWithDecisionFlowResult:
            async with semaphore:
                return await self.scan_with_decision_flow(
                    symbol=symbol,
                    timeframe=timeframe,
                    exchange=exchange,
                    market_type=market_type,
                )
        
        tasks = [scan_with_semaphore(s) for s in symbols]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Обрабатываем исключения
        final_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                final_results.append(
                    ScanWithDecisionFlowResult(
                        decision=DecisionFlowResult(
                            status=DecisionStatus.ERROR,
                            reasons=[str(result)],
                            symbol=symbols[i],
                            timeframe=timeframe,
                        ),
                    )
                )
            else:
                final_results.append(result)
        
        return final_results
    
    def get_allowed_signals(
        self,
        results: list[ScanWithDecisionFlowResult],
    ) -> list[ScanWithDecisionFlowResult]:
        """
        Отфильтровать только разрешённые сигналы.
        
        Args:
            results: список результатов сканирования
            
        Returns:
            Список результатов с ALLOW или LIMIT
        """
        return [r for r in results if r.is_allowed and r.has_signal]

