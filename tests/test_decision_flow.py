"""
Тесты для DecisionFlow.

Проверяют:
- Полный pipeline: Regime → Signal → Risk → Meta
- Остановка на каждом уровне
- Статусы ALLOW/BLOCK/LIMIT/HOLD
"""
from __future__ import annotations

from datetime import datetime, UTC
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pandas as pd
import numpy as np
import pytest

from src.config import Exchange, MarketType, RegimeTrend, RegimeVolatility, SignalDirection
from src.level_up.decision_flow.contracts import DecisionFlowResult, DecisionStatus
from src.level_up.decision_flow.orchestrator import (
    DecisionFlowOrchestrator,
    DecisionFlowConfig,
)
from src.level_up.data_snapshot.contracts import MarketSnapshot
from src.level_up.market_regime_gate.gate import MarketRegimeGate
from src.level_up.risk_engine.engine import RiskEngine
from src.level_up.meta_control.controller import MetaController


@pytest.fixture
def mock_regime_snapshot_allowed() -> MagicMock:
    """Regime snapshot: allowed."""
    regime = MagicMock()
    regime.trend = RegimeTrend.UP
    regime.volatility = RegimeVolatility.NORMAL
    regime.trend_strength = 0.6
    return regime


@pytest.fixture
def mock_regime_snapshot_blocked() -> MagicMock:
    """Regime snapshot: blocked (RANGE + HIGH)."""
    regime = MagicMock()
    regime.trend = RegimeTrend.RANGE
    regime.volatility = RegimeVolatility.HIGH
    regime.trend_strength = 0.2
    return regime


@pytest.fixture
def mock_features_snapshot() -> MagicMock:
    """Features snapshot."""
    features = MagicMock()
    features.atr_percentile = 0.5
    features.to_array.return_value = np.zeros(20)
    return features


@pytest.fixture
def mock_snapshot_allowed(
    mock_regime_snapshot_allowed: MagicMock,
    mock_features_snapshot: MagicMock,
) -> MarketSnapshot:
    """MarketSnapshot: allowed."""
    df = pd.DataFrame({
        "timestamp": pd.date_range("2024-01-01", periods=250, freq="1h"),
        "open": np.random.uniform(40000, 50000, 250),
        "high": np.random.uniform(40000, 50000, 250),
        "low": np.random.uniform(40000, 50000, 250),
        "close": np.random.uniform(40000, 50000, 250),
        "volume": np.random.uniform(100, 1000, 250),
    })
    
    return MarketSnapshot(
        symbol="BTC/USDT",
        exchange=Exchange.BINANCE,
        market_type=MarketType.SPOT,
        timeframe="1h",
        ohlcv_df=df,
        regime_snapshot=mock_regime_snapshot_allowed,
        features_snapshot=mock_features_snapshot,
    )


@pytest.fixture
def mock_snapshot_blocked(mock_regime_snapshot_blocked: MagicMock) -> MarketSnapshot:
    """MarketSnapshot: blocked by regime."""
    df = pd.DataFrame({
        "timestamp": pd.date_range("2024-01-01", periods=250, freq="1h"),
        "open": np.random.uniform(40000, 50000, 250),
        "high": np.random.uniform(40000, 50000, 250),
        "low": np.random.uniform(40000, 50000, 250),
        "close": np.random.uniform(40000, 50000, 250),
        "volume": np.random.uniform(100, 1000, 250),
    })
    
    return MarketSnapshot(
        symbol="BTC/USDT",
        exchange=Exchange.BINANCE,
        market_type=MarketType.SPOT,
        timeframe="1h",
        ohlcv_df=df,
        regime_snapshot=mock_regime_snapshot_blocked,
    )


@pytest.fixture
def mock_signal_model_with_signal() -> MagicMock:
    """Signal model: возвращает сигнал."""
    from src.level_up.signal_models.protocols import SignalModelResult
    
    model = MagicMock()
    model.model_id = "trend_continuation"
    model.is_enabled = True
    model.should_activate.return_value = True
    
    # Создаём mock candidate
    candidate = MagicMock()
    candidate.symbol = "BTC/USDT"
    candidate.timeframe = "1h"
    candidate.direction = SignalDirection.BUY
    candidate.confidence = 0.70
    candidate.risk_reward = 2.5
    candidate.entry_price = Decimal("50000")
    candidate.entry_zone_low = Decimal("49500")
    candidate.entry_zone_high = Decimal("50500")
    candidate.stop_loss = Decimal("48000")
    candidate.tp1 = Decimal("52000")
    candidate.tp2 = Decimal("54000")
    candidate.tp3 = Decimal("56000")
    candidate.model_version = "v1.0"
    
    regime = MagicMock()
    regime.trend = RegimeTrend.UP
    regime.volatility = RegimeVolatility.NORMAL
    candidate.regime = regime
    
    features = MagicMock()
    features.atr_percentile = 0.5
    candidate.features_snapshot = features
    
    result = SignalModelResult.signal(
        candidate=candidate,
        model_id="trend_continuation",
        model_version="v1.0",
        inference_time_ms=50.0,
    )
    
    model.predict = AsyncMock(return_value=result)
    
    return model


@pytest.fixture
def mock_signal_model_hold() -> MagicMock:
    """Signal model: возвращает HOLD."""
    from src.level_up.signal_models.protocols import SignalModelResult
    
    model = MagicMock()
    model.model_id = "trend_continuation"
    model.is_enabled = True
    model.should_activate.return_value = True
    
    result = SignalModelResult.hold(
        reason="Low confidence",
        model_id="trend_continuation",
    )
    
    model.predict = AsyncMock(return_value=result)
    
    return model


@pytest.fixture
def mock_signal_model_not_activated() -> MagicMock:
    """Signal model: не активируется."""
    model = MagicMock()
    model.model_id = "trend_continuation"
    model.is_enabled = True
    model.should_activate.return_value = False
    
    return model


class TestDecisionFlowResult:
    """Тесты контракта DecisionFlowResult."""
    
    def test_hold_factory(self) -> None:
        """Тест: фабрика hold."""
        result = DecisionFlowResult.hold(
            reason="No signal",
            symbol="BTC/USDT",
            timeframe="1h",
        )
        
        assert result.status == DecisionStatus.HOLD
        assert result.is_hold
        assert not result.has_signal
    
    def test_block_factory(self) -> None:
        """Тест: фабрика block."""
        result = DecisionFlowResult.block(
            reasons=["Regime blocked"],
            level="market_regime_gate",
            symbol="BTC/USDT",
            timeframe="1h",
        )
        
        assert result.status == DecisionStatus.BLOCK
        assert result.is_blocked
        assert result.blocked_at_level == "market_regime_gate"
    
    def test_allow_factory(self) -> None:
        """Тест: фабрика allow."""
        result = DecisionFlowResult.allow(
            symbol="BTC/USDT",
            timeframe="1h",
        )
        
        assert result.status == DecisionStatus.ALLOW
        assert result.is_allowed


class TestDecisionFlowOrchestrator:
    """Тесты DecisionFlowOrchestrator."""
    
    @pytest.mark.asyncio
    async def test_block_at_regime_gate(
        self,
        mock_snapshot_blocked: MarketSnapshot,
        mock_signal_model_with_signal: MagicMock,
    ) -> None:
        """Тест: BLOCK на уровне MarketRegimeGate."""
        orchestrator = DecisionFlowOrchestrator()
        
        result = await orchestrator.run(
            snapshot=mock_snapshot_blocked,
            signal_model=mock_signal_model_with_signal,
        )
        
        assert result.status == DecisionStatus.BLOCK
        assert result.blocked_at_level == "market_regime_gate"
        # Signal model не должен был вызываться
        mock_signal_model_with_signal.predict.assert_not_called()
    
    @pytest.mark.asyncio
    async def test_hold_no_signal(
        self,
        mock_snapshot_allowed: MarketSnapshot,
        mock_signal_model_hold: MagicMock,
    ) -> None:
        """Тест: HOLD когда модель не даёт сигнал."""
        orchestrator = DecisionFlowOrchestrator()
        
        result = await orchestrator.run(
            snapshot=mock_snapshot_allowed,
            signal_model=mock_signal_model_hold,
        )
        
        assert result.status == DecisionStatus.HOLD
        assert result.is_hold
    
    @pytest.mark.asyncio
    async def test_hold_model_not_activated(
        self,
        mock_snapshot_allowed: MarketSnapshot,
        mock_signal_model_not_activated: MagicMock,
    ) -> None:
        """Тест: HOLD когда модель не активируется."""
        orchestrator = DecisionFlowOrchestrator()
        
        result = await orchestrator.run(
            snapshot=mock_snapshot_allowed,
            signal_model=mock_signal_model_not_activated,
        )
        
        assert result.status == DecisionStatus.HOLD
    
    @pytest.mark.asyncio
    async def test_allow_full_pipeline(
        self,
        mock_snapshot_allowed: MarketSnapshot,
        mock_signal_model_with_signal: MagicMock,
    ) -> None:
        """Тест: ALLOW через полный pipeline."""
        config = DecisionFlowConfig(skip_meta_control=True)
        orchestrator = DecisionFlowOrchestrator(config=config)
        
        result = await orchestrator.run(
            snapshot=mock_snapshot_allowed,
            signal_model=mock_signal_model_with_signal,
        )
        
        assert result.status == DecisionStatus.ALLOW
        assert result.has_signal
        assert result.regime_decision is not None
        assert result.regime_decision.allowed
        assert result.signal_result is not None
        assert result.risk_decision is not None
    
    @pytest.mark.asyncio
    async def test_block_at_meta_control(
        self,
        mock_snapshot_allowed: MarketSnapshot,
        mock_signal_model_with_signal: MagicMock,
    ) -> None:
        """Тест: BLOCK на уровне MetaControl."""
        # Создаём MetaController с заблокированной моделью
        meta_controller = MetaController()
        meta_controller.disable_model(
            mock_signal_model_with_signal.model_id,
            reason="Test disable",
        )
        
        orchestrator = DecisionFlowOrchestrator(
            meta_controller=meta_controller,
        )
        
        result = await orchestrator.run(
            snapshot=mock_snapshot_allowed,
            signal_model=mock_signal_model_with_signal,
        )
        
        assert result.status == DecisionStatus.BLOCK
        assert result.blocked_at_level == "meta_control"

