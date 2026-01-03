"""
DecisionFlowOrchestrator — склейка всех уровней.

Реализует pipeline:
[1] Market Regime Gate → allowed=false → BLOCK
[2] Whale Context → risk=HIGH → BLOCK (когда будет реализован)
[3] Signal Model → нет сигнала → HOLD
[4] Risk Engine → BLOCK/LIMIT/ALLOW
[5] Meta Control → модель отключена → BLOCK
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

from src.config import get_logger
from src.level_up.decision_flow.contracts import (
    DecisionFlowResult,
    DecisionStatus,
)
from src.level_up.market_regime_gate.gate import MarketRegimeGate
from src.level_up.risk_engine.engine import RiskEngine
from src.level_up.meta_control.controller import MetaController
from src.level_up.whale_context import is_whale_context_enabled

if TYPE_CHECKING:
    from src.level_up.data_snapshot.contracts import MarketSnapshot
    from src.level_up.signal_models.protocols import SignalModelProtocol

logger = get_logger(__name__)


@dataclass
class DecisionFlowConfig:
    """Конфигурация Decision Flow."""
    
    # Включить ли проверку Whale Context
    whale_context_enabled: bool = False
    
    # Пропускать ли Meta Control
    skip_meta_control: bool = False
    
    @classmethod
    def default(cls) -> "DecisionFlowConfig":
        """Дефолтная конфигурация."""
        return cls(
            whale_context_enabled=is_whale_context_enabled(),
        )
    
    @classmethod
    def from_settings(cls) -> "DecisionFlowConfig":
        """Создать из настроек приложения."""
        from src.config import get_settings
        settings = get_settings()
        return cls(
            whale_context_enabled=settings.level_up_whale_context_lite_enabled,
        )


class DecisionFlowOrchestrator:
    """
    Оркестратор Decision Flow.
    
    Собирает все уровни в единый pipeline.
    """
    
    def __init__(
        self,
        regime_gate: MarketRegimeGate | None = None,
        risk_engine: RiskEngine | None = None,
        meta_controller: MetaController | None = None,
        config: DecisionFlowConfig | None = None,
    ) -> None:
        self.regime_gate = regime_gate or MarketRegimeGate()
        self.risk_engine = risk_engine or RiskEngine()
        self.meta_controller = meta_controller or MetaController()
        self.config = config or DecisionFlowConfig.default()
    
    async def run(
        self,
        snapshot: "MarketSnapshot",
        signal_model: "SignalModelProtocol",
    ) -> DecisionFlowResult:
        """
        Выполнить полный decision flow.
        
        Args:
            snapshot: срез рынка
            signal_model: модель для генерации сигнала
            
        Returns:
            DecisionFlowResult с финальным решением
        """
        start_time = time.perf_counter()
        
        symbol = snapshot.symbol
        timeframe = snapshot.timeframe
        
        # [1] Market Regime Gate
        regime_decision = self.regime_gate.evaluate_snapshot(snapshot)
        
        if not regime_decision.allowed:
            elapsed = (time.perf_counter() - start_time) * 1000
            logger.debug(
                f"DecisionFlow [{symbol}]: BLOCK at MarketRegimeGate - "
                f"{regime_decision.get_block_reasons_text()}"
            )
            return DecisionFlowResult.block(
                reasons=regime_decision.get_block_reasons_text(),
                level="market_regime_gate",
                symbol=symbol,
                timeframe=timeframe,
                regime_decision=regime_decision,
            )
        
        # [2] Whale Context (Lite version on public data)
        whale_decision = None
        if self.config.whale_context_enabled:
            from src.level_up.whale_context import WhaleContextLiteEvaluator
            
            whale_evaluator = WhaleContextLiteEvaluator()
            whale_decision = whale_evaluator.evaluate_from_snapshot_only(snapshot)
            
            if whale_decision.should_block:
                elapsed = (time.perf_counter() - start_time) * 1000
                logger.debug(
                    f"DecisionFlow [{symbol}]: BLOCK at WhaleContext - "
                    f"{whale_decision.get_reasons_text()}"
                )
                return DecisionFlowResult.block(
                    reasons=whale_decision.get_reasons_text(),
                    level="whale_context",
                    symbol=symbol,
                    timeframe=timeframe,
                    regime_decision=regime_decision,
                    whale_decision=whale_decision,
                )
        
        # [5] Meta Control (проверяем ДО генерации сигнала)
        meta_status = None
        if not self.config.skip_meta_control:
            meta_status = self.meta_controller.check_model(signal_model.model_id)
            
            if meta_status.should_skip:
                elapsed = (time.perf_counter() - start_time) * 1000
                logger.debug(
                    f"DecisionFlow [{symbol}]: BLOCK at MetaControl - "
                    f"{meta_status.reason}"
                )
                return DecisionFlowResult.block(
                    reasons=[meta_status.reason],
                    level="meta_control",
                    symbol=symbol,
                    timeframe=timeframe,
                    regime_decision=regime_decision,
                    meta_status=meta_status,
                )
        
        # [3] Signal Model
        if not signal_model.should_activate(snapshot):
            elapsed = (time.perf_counter() - start_time) * 1000
            return DecisionFlowResult.hold(
                reason="Model conditions not met",
                symbol=symbol,
                timeframe=timeframe,
            )
        
        signal_result = await signal_model.predict(snapshot)
        
        if signal_result.is_error:
            # Записываем ошибку в Meta Control
            self.meta_controller.record_error(signal_model.model_id)
            
            elapsed = (time.perf_counter() - start_time) * 1000
            return DecisionFlowResult(
                status=DecisionStatus.ERROR,
                reasons=[signal_result.error or "Unknown error"],
                symbol=symbol,
                timeframe=timeframe,
                signal_result=signal_result,
                total_time_ms=elapsed,
            )
        
        if signal_result.is_hold:
            elapsed = (time.perf_counter() - start_time) * 1000
            return DecisionFlowResult.hold(
                reason=signal_result.hold_reason or "No signal",
                symbol=symbol,
                timeframe=timeframe,
                signal_result=signal_result,
            )
        
        # Есть сигнал → записываем успех
        self.meta_controller.record_success(signal_model.model_id)
        
        # [4] Risk Engine
        assert signal_result.candidate is not None
        
        risk_decision = self.risk_engine.evaluate(
            candidate=signal_result.candidate,
            snapshot=snapshot,
            whale_decision=whale_decision,
        )
        
        elapsed = (time.perf_counter() - start_time) * 1000
        
        if risk_decision.is_blocked:
            logger.debug(
                f"DecisionFlow [{symbol}]: BLOCK at RiskEngine - "
                f"{risk_decision.reasons}"
            )
            return DecisionFlowResult.block(
                reasons=risk_decision.reasons,
                level="risk_engine",
                symbol=symbol,
                timeframe=timeframe,
                regime_decision=regime_decision,
                signal_result=signal_result,
                risk_decision=risk_decision,
            )
        
        if risk_decision.is_limited:
            logger.debug(
                f"DecisionFlow [{symbol}]: LIMIT - {risk_decision.reasons}"
            )
            return DecisionFlowResult.limit(
                reasons=risk_decision.reasons,
                symbol=symbol,
                timeframe=timeframe,
                regime_decision=regime_decision,
                signal_result=signal_result,
                risk_decision=risk_decision,
            )
        
        # ALLOW
        logger.debug(f"DecisionFlow [{symbol}]: ALLOW")
        result = DecisionFlowResult.allow(
            symbol=symbol,
            timeframe=timeframe,
            regime_decision=regime_decision,
            whale_decision=whale_decision,
            signal_result=signal_result,
            risk_decision=risk_decision,
            meta_status=meta_status,
        )
        result.total_time_ms = elapsed
        
        return result

