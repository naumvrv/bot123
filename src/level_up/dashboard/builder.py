"""
Dashboard Builder — сборка dashboard из MarketSnapshot и решений уровней.

Использует:
- MarketSnapshotBuilder для получения данных
- MarketRegimeGate для оценки режима
- WhaleContextLiteEvaluator для оценки whale risk
- MetaController для статуса модели
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from src.config import get_logger, get_settings, MarketType
from src.level_up.dashboard.contracts import (
    DashboardSnapshot,
    DashboardStatus,
    TransitionInfo,
)
from src.level_up.market_regime_gate import (
    MarketRegimeGate,
    TransitionFilter,
)
from src.level_up.meta_control import MetaController

if TYPE_CHECKING:
    from src.level_up.data_snapshot.contracts import MarketSnapshot

logger = get_logger(__name__)


class DashboardBuilder:
    """
    Строит DashboardSnapshot из MarketSnapshot.
    
    Собирает информацию из всех уровней decision-flow.
    """
    
    def __init__(
        self,
        regime_gate: MarketRegimeGate | None = None,
        meta_controller: MetaController | None = None,
        default_model_id: str = "trend_continuation",
    ) -> None:
        self.regime_gate = regime_gate or MarketRegimeGate()
        self.meta_controller = meta_controller or MetaController()
        self.default_model_id = default_model_id
        
        # Transition filter (опционально, по флагу)
        settings = get_settings()
        self._transition_filter = None
        if settings.level_up_transition_filter_enabled:
            self._transition_filter = TransitionFilter()
        
        # Whale context lite (опционально, по флагу)
        self._whale_enabled = settings.level_up_whale_context_lite_enabled
    
    def build(
        self,
        snapshot: "MarketSnapshot",
        model_id: str | None = None,
    ) -> DashboardSnapshot:
        """
        Построить DashboardSnapshot.
        
        Args:
            snapshot: срез рынка
            model_id: ID модели для MetaControl
            
        Returns:
            DashboardSnapshot
        """
        model_id = model_id or self.default_model_id
        
        # 1. Market Regime
        regime_decision = self.regime_gate.evaluate_snapshot(snapshot)
        
        # 2. Transition Filter (если включён)
        transition_info = TransitionInfo()
        if self._transition_filter is not None and snapshot.ohlcv_df is not None:
            transition_result = self._transition_filter.evaluate(snapshot.ohlcv_df)
            transition_info = TransitionInfo(
                detected=transition_result.is_transition,
                reasons=transition_result.reasons,
            )
        
        # 3. Whale Context Lite (если включён)
        whale_risk = "unknown"
        whale_bias = "neutral"
        whale_reasons: list[str] = []
        whale_should_block = False
        
        if self._whale_enabled:
            from src.level_up.whale_context import WhaleContextLiteEvaluator
            
            whale_evaluator = WhaleContextLiteEvaluator()
            whale_decision = whale_evaluator.evaluate_from_snapshot_only(snapshot)
            
            whale_risk = whale_decision.risk.value
            whale_bias = whale_decision.bias.value
            whale_reasons = whale_decision.reasons
            whale_should_block = whale_decision.should_block
        
        # 4. Meta Control
        meta_status = self.meta_controller.check_model(model_id)
        
        # 5. Определяем общий статус
        status = DashboardStatus.OK
        status_reason = "Торговля разрешена"
        
        if not regime_decision.allowed:
            status = DashboardStatus.BLOCKED
            reasons = regime_decision.get_block_reasons_text()
            status_reason = reasons[0] if reasons else "Режим рынка неблагоприятный"
        elif whale_should_block:
            status = DashboardStatus.BLOCKED
            status_reason = whale_reasons[0] if whale_reasons else "Высокий риск от китов"
        elif not meta_status.is_enabled:
            status = DashboardStatus.BLOCKED
            status_reason = meta_status.reason or "Модель отключена"
        elif regime_decision.spot_only or regime_decision.reduced_size or whale_risk == "medium":
            status = DashboardStatus.CAUTION
            if regime_decision.spot_only:
                status_reason = "Только спот"
            elif regime_decision.reduced_size:
                status_reason = "Рекомендован уменьшенный размер"
            else:
                status_reason = "Повышенный риск"
        
        # 6. Собираем DashboardSnapshot
        return DashboardSnapshot(
            symbol=snapshot.symbol,
            timeframe=snapshot.timeframe,
            exchange=snapshot.exchange,
            market_type=snapshot.market_type,
            timestamp=snapshot.timestamp,
            status=status,
            status_reason=status_reason,
            # Regime
            regime_allowed=regime_decision.allowed,
            regime_trend=regime_decision.trend.value if regime_decision.trend else None,
            regime_volatility=regime_decision.volatility.value if regime_decision.volatility else None,
            regime_block_reasons=regime_decision.get_block_reasons_text(),
            regime_spot_only=regime_decision.spot_only,
            regime_reduced_size=regime_decision.reduced_size,
            # Transition
            transition=transition_info,
            # Whale
            whale_enabled=self._whale_enabled,
            whale_risk=whale_risk,
            whale_bias=whale_bias,
            whale_reasons=whale_reasons,
            whale_should_block=whale_should_block,
            # Meta
            meta_enabled=meta_status.is_enabled,
            meta_health=meta_status.health.value,
            meta_cooldown_hours=meta_status.cooldown_hours,
            meta_reason=meta_status.reason,
            meta_win_rate=meta_status.win_rate,
            meta_drawdown=meta_status.drawdown_pct,
        )
    
    async def build_for_symbol(
        self,
        symbol: str,
        timeframe: str,
        exchange: str,
        market_type: str,
        collector,
        feature_builder,
    ) -> DashboardSnapshot | None:
        """
        Построить dashboard для конкретного символа.
        
        Args:
            symbol: символ
            timeframe: таймфрейм
            exchange: биржа
            market_type: тип рынка
            collector: коллектор данных
            feature_builder: builder фич
            
        Returns:
            DashboardSnapshot или None если не удалось собрать данные
        """
        from src.level_up.data_snapshot.builder import MarketSnapshotBuilder
        
        snapshot_builder = MarketSnapshotBuilder(collector, feature_builder)
        
        snapshot = await snapshot_builder.build_snapshot(
            symbol=symbol,
            timeframe=timeframe,
            exchange=exchange,
            market_type=market_type,
        )
        
        if snapshot is None:
            logger.debug(f"Dashboard: no snapshot for {symbol} {timeframe}")
            return None
        
        return self.build(snapshot)

