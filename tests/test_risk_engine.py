"""
Тесты для RiskEngine.

Проверяют:
- Статусы ALLOW/BLOCK/LIMIT
- Проверки confidence, R:R, regime, volatility
- Ограничения (spot_only, reduced_size)
"""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from src.config import RegimeTrend, RegimeVolatility, SignalDirection
from src.level_up.risk_engine.contracts import (
    RiskDecision,
    RiskDecisionStatus,
    RiskLimit,
)
from src.level_up.risk_engine.engine import RiskEngine, RiskEngineConfig


@pytest.fixture
def mock_candidate_good() -> MagicMock:
    """Хороший кандидат: высокий confidence, хороший R:R, тренд."""
    candidate = MagicMock()
    candidate.symbol = "BTC/USDT"
    candidate.direction = SignalDirection.BUY
    candidate.confidence = 0.65
    candidate.risk_reward = 2.5
    
    regime = MagicMock()
    regime.trend = RegimeTrend.UP
    regime.volatility = RegimeVolatility.NORMAL
    candidate.regime = regime
    
    features = MagicMock()
    features.atr_percentile = 0.5  # 50%
    candidate.features_snapshot = features
    
    return candidate


@pytest.fixture
def mock_candidate_low_confidence() -> MagicMock:
    """Кандидат с низким confidence."""
    candidate = MagicMock()
    candidate.symbol = "ETH/USDT"
    candidate.direction = SignalDirection.BUY
    candidate.confidence = 0.45  # < 0.55
    candidate.risk_reward = 2.5
    
    regime = MagicMock()
    regime.trend = RegimeTrend.UP
    regime.volatility = RegimeVolatility.NORMAL
    candidate.regime = regime
    
    features = MagicMock()
    features.atr_percentile = 0.5
    candidate.features_snapshot = features
    
    return candidate


@pytest.fixture
def mock_candidate_low_rr() -> MagicMock:
    """Кандидат с низким R:R."""
    candidate = MagicMock()
    candidate.symbol = "SOL/USDT"
    candidate.direction = SignalDirection.SELL
    candidate.confidence = 0.70
    candidate.risk_reward = 1.2  # < 2.0
    
    regime = MagicMock()
    regime.trend = RegimeTrend.DOWN
    regime.volatility = RegimeVolatility.NORMAL
    candidate.regime = regime
    
    features = MagicMock()
    features.atr_percentile = 0.5
    candidate.features_snapshot = features
    
    return candidate


@pytest.fixture
def mock_candidate_range() -> MagicMock:
    """Кандидат в RANGE."""
    candidate = MagicMock()
    candidate.symbol = "ADA/USDT"
    candidate.direction = SignalDirection.BUY
    candidate.confidence = 0.65
    candidate.risk_reward = 2.5
    
    regime = MagicMock()
    regime.trend = RegimeTrend.RANGE
    regime.volatility = RegimeVolatility.NORMAL
    candidate.regime = regime
    
    features = MagicMock()
    features.atr_percentile = 0.5
    candidate.features_snapshot = features
    
    return candidate


@pytest.fixture
def mock_candidate_high_vol() -> MagicMock:
    """Кандидат с высокой волатильностью."""
    candidate = MagicMock()
    candidate.symbol = "DOGE/USDT"
    candidate.direction = SignalDirection.BUY
    candidate.confidence = 0.65
    candidate.risk_reward = 2.5
    
    regime = MagicMock()
    regime.trend = RegimeTrend.UP
    regime.volatility = RegimeVolatility.HIGH
    candidate.regime = regime
    
    features = MagicMock()
    features.atr_percentile = 0.85  # 85% > 75%
    candidate.features_snapshot = features
    
    return candidate


class TestRiskDecisionContract:
    """Тесты контракта RiskDecision."""
    
    def test_allow_factory(self) -> None:
        """Тест: фабрика allow."""
        decision = RiskDecision.allow()
        
        assert decision.status == RiskDecisionStatus.ALLOW
        assert decision.is_allowed
        assert not decision.is_blocked
    
    def test_block_factory(self) -> None:
        """Тест: фабрика block."""
        decision = RiskDecision.block(
            reasons=["Low confidence"],
            confidence_ok=False,
        )
        
        assert decision.status == RiskDecisionStatus.BLOCK
        assert decision.is_blocked
        assert not decision.is_allowed
        assert not decision.confidence_ok
    
    def test_limit_factory(self) -> None:
        """Тест: фабрика limit."""
        decision = RiskDecision.limit(
            limits=[RiskLimit.SPOT_ONLY],
            reasons=["RANGE detected"],
        )
        
        assert decision.status == RiskDecisionStatus.LIMIT
        assert decision.is_limited
        assert decision.is_allowed  # LIMIT = allowed with restrictions
        assert RiskLimit.SPOT_ONLY in decision.limits


class TestRiskEngine:
    """Тесты RiskEngine."""
    
    def test_allow_good_candidate(self, mock_candidate_good: MagicMock) -> None:
        """Тест: ALLOW для хорошего кандидата."""
        engine = RiskEngine()
        decision = engine.evaluate(mock_candidate_good)
        
        assert decision.status == RiskDecisionStatus.ALLOW
        assert decision.is_allowed
        assert len(decision.limits) == 0
    
    def test_block_low_confidence(self, mock_candidate_low_confidence: MagicMock) -> None:
        """Тест: BLOCK при низком confidence."""
        engine = RiskEngine()
        decision = engine.evaluate(mock_candidate_low_confidence)
        
        assert decision.status == RiskDecisionStatus.BLOCK
        assert not decision.confidence_ok
        assert any("уверенность" in r.lower() for r in decision.reasons)
    
    def test_block_low_rr(self, mock_candidate_low_rr: MagicMock) -> None:
        """Тест: BLOCK при низком R:R."""
        engine = RiskEngine()
        decision = engine.evaluate(mock_candidate_low_rr)
        
        assert decision.status == RiskDecisionStatus.BLOCK
        assert not decision.rr_ok
        assert any("r:r" in r.lower() for r in decision.reasons)
    
    def test_limit_range_spot_only(self, mock_candidate_range: MagicMock) -> None:
        """Тест: LIMIT (spot_only) при RANGE."""
        config = RiskEngineConfig(range_spot_only=True)
        engine = RiskEngine(config)
        decision = engine.evaluate(mock_candidate_range)
        
        assert decision.status == RiskDecisionStatus.LIMIT
        assert RiskLimit.SPOT_ONLY in decision.limits
    
    def test_limit_high_vol_reduced_size(self, mock_candidate_high_vol: MagicMock) -> None:
        """Тест: LIMIT (reduced_size) при высокой волатильности."""
        config = RiskEngineConfig(high_vol_reduced_size=True)
        engine = RiskEngine(config)
        decision = engine.evaluate(mock_candidate_high_vol)
        
        assert decision.status == RiskDecisionStatus.LIMIT
        assert RiskLimit.REDUCED_SIZE in decision.limits
        assert RiskLimit.NO_LEVERAGE in decision.limits
    
    def test_config_custom_thresholds(self, mock_candidate_low_confidence: MagicMock) -> None:
        """Тест: кастомные пороги в конфиге."""
        # Понижаем порог confidence до 0.40
        config = RiskEngineConfig(min_confidence=0.40)
        engine = RiskEngine(config)
        
        # Теперь 0.45 > 0.40, должен быть ALLOW
        decision = engine.evaluate(mock_candidate_low_confidence)
        
        assert decision.status == RiskDecisionStatus.ALLOW


class TestRiskEngineWithWhaleContext:
    """Тесты RiskEngine с WhaleContext."""
    
    def test_block_whale_risk_high(self, mock_candidate_good: MagicMock) -> None:
        """Тест: BLOCK при whale_risk=HIGH."""
        from src.level_up.whale_context.contracts import (
            WhaleContextDecision,
            WhaleBias,
            WhaleRisk,
        )
        
        whale_decision = WhaleContextDecision(
            bias=WhaleBias.BEARISH,
            risk=WhaleRisk.HIGH,
            reasons=["Высокий funding rate"],
            data_available=True,
        )
        
        engine = RiskEngine()
        decision = engine.evaluate(
            mock_candidate_good,
            whale_decision=whale_decision,
        )
        
        assert decision.status == RiskDecisionStatus.BLOCK
        assert not decision.whale_risk_ok

