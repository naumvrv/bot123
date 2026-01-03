"""
Тесты для MarketRegimeGate.

Проверяют:
- Блокировка RANGE
- Блокировка HIGH volatility
- Комбинация RANGE + HIGH_VOL
- Ограничения (spot_only, reduced_size)
"""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.config import RegimeTrend, RegimeVolatility
from src.level_up.market_regime_gate.contracts import (
    MarketRegimeDecision,
    RegimeBlockReason,
)
from src.level_up.market_regime_gate.gate import (
    MarketRegimeGate,
    MarketRegimeGateConfig,
)


@pytest.fixture
def mock_regime_up_normal() -> MagicMock:
    """Режим: тренд вверх, нормальная волатильность."""
    regime = MagicMock()
    regime.trend = RegimeTrend.UP
    regime.volatility = RegimeVolatility.NORMAL
    regime.trend_strength = 0.6
    return regime


@pytest.fixture
def mock_regime_range_normal() -> MagicMock:
    """Режим: флэт, нормальная волатильность."""
    regime = MagicMock()
    regime.trend = RegimeTrend.RANGE
    regime.volatility = RegimeVolatility.NORMAL
    regime.trend_strength = 0.2
    return regime


@pytest.fixture
def mock_regime_up_high_vol() -> MagicMock:
    """Режим: тренд вверх, высокая волатильность."""
    regime = MagicMock()
    regime.trend = RegimeTrend.UP
    regime.volatility = RegimeVolatility.HIGH
    regime.trend_strength = 0.5
    return regime


@pytest.fixture
def mock_regime_range_high_vol() -> MagicMock:
    """Режим: флэт + высокая волатильность (опасно)."""
    regime = MagicMock()
    regime.trend = RegimeTrend.RANGE
    regime.volatility = RegimeVolatility.HIGH
    regime.trend_strength = 0.1
    return regime


class TestMarketRegimeDecision:
    """Тесты контракта MarketRegimeDecision."""
    
    def test_allow_factory(self) -> None:
        """Тест: фабрика allow."""
        decision = MarketRegimeDecision.allow(
            trend=RegimeTrend.UP,
            volatility=RegimeVolatility.NORMAL,
            trend_strength=0.7,
        )
        
        assert decision.allowed is True
        assert decision.trend == RegimeTrend.UP
        assert len(decision.block_reasons) == 0
    
    def test_block_factory(self) -> None:
        """Тест: фабрика block."""
        decision = MarketRegimeDecision.block(
            reasons=[RegimeBlockReason.NO_TREND],
            trend=RegimeTrend.RANGE,
        )
        
        assert decision.allowed is False
        assert RegimeBlockReason.NO_TREND in decision.block_reasons
    
    def test_get_block_reasons_text(self) -> None:
        """Тест: текст причин блокировки."""
        decision = MarketRegimeDecision.block(
            reasons=[RegimeBlockReason.NO_TREND, RegimeBlockReason.HIGH_VOLATILITY],
        )
        
        texts = decision.get_block_reasons_text()
        
        assert len(texts) == 2
        assert "флэте" in texts[0].lower() or "тренд" in texts[0].lower()


class TestMarketRegimeGate:
    """Тесты MarketRegimeGate."""
    
    def test_allow_trend_up_normal_vol(self, mock_regime_up_normal: MagicMock) -> None:
        """Тест: ALLOW при тренде вверх и нормальной волатильности."""
        gate = MarketRegimeGate()
        decision = gate.evaluate(mock_regime_up_normal, is_futures=False)
        
        assert decision.allowed is True
        assert not decision.spot_only
        assert not decision.reduced_size
    
    def test_allow_trend_up_futures(self, mock_regime_up_normal: MagicMock) -> None:
        """Тест: ALLOW для фьючерсов при хорошем тренде."""
        gate = MarketRegimeGate()
        decision = gate.evaluate(mock_regime_up_normal, is_futures=True)
        
        assert decision.allowed is True
    
    def test_block_range_futures(self, mock_regime_range_normal: MagicMock) -> None:
        """Тест: BLOCK для фьючерсов при RANGE."""
        gate = MarketRegimeGate()
        decision = gate.evaluate(mock_regime_range_normal, is_futures=True)
        
        assert decision.allowed is False
        assert RegimeBlockReason.NO_TREND in decision.block_reasons
    
    def test_allow_range_spot_with_reduced_size(
        self, mock_regime_range_normal: MagicMock
    ) -> None:
        """Тест: ALLOW для спота при RANGE, но с reduced_size."""
        gate = MarketRegimeGate()
        decision = gate.evaluate(mock_regime_range_normal, is_futures=False)
        
        assert decision.allowed is True
        assert decision.reduced_size is True
    
    def test_block_high_vol_futures(self, mock_regime_up_high_vol: MagicMock) -> None:
        """Тест: BLOCK для фьючерсов при HIGH volatility."""
        gate = MarketRegimeGate()
        decision = gate.evaluate(mock_regime_up_high_vol, is_futures=True)
        
        assert decision.allowed is False
        assert RegimeBlockReason.HIGH_VOLATILITY in decision.block_reasons
    
    def test_allow_high_vol_spot_only(self, mock_regime_up_high_vol: MagicMock) -> None:
        """Тест: ALLOW для спота при HIGH vol, но spot_only=True."""
        gate = MarketRegimeGate()
        decision = gate.evaluate(mock_regime_up_high_vol, is_futures=False)
        
        assert decision.allowed is True
        assert decision.spot_only is True
    
    def test_block_range_high_vol_absolute(
        self, mock_regime_range_high_vol: MagicMock
    ) -> None:
        """Тест: BLOCK абсолютный при RANGE + HIGH_VOL."""
        gate = MarketRegimeGate()
        
        # Проверяем и для спота, и для фьючерсов
        decision_spot = gate.evaluate(mock_regime_range_high_vol, is_futures=False)
        decision_futures = gate.evaluate(mock_regime_range_high_vol, is_futures=True)
        
        # Оба должны быть заблокированы
        assert decision_spot.allowed is False
        assert decision_futures.allowed is False
        assert RegimeBlockReason.RANGE_HIGH_VOL in decision_spot.block_reasons
    
    def test_config_disable_range_block(
        self, mock_regime_range_normal: MagicMock
    ) -> None:
        """Тест: отключение блокировки RANGE через config."""
        config = MarketRegimeGateConfig(block_range=False)
        gate = MarketRegimeGate(config)
        
        decision = gate.evaluate(mock_regime_range_normal, is_futures=True)
        
        # RANGE не должен блокировать
        assert decision.allowed is True


class TestMarketRegimeGateWithSnapshot:
    """Тесты MarketRegimeGate с MarketSnapshot."""
    
    def test_evaluate_snapshot_no_regime(self) -> None:
        """Тест: BLOCK при отсутствии данных режима."""
        from src.config import Exchange, MarketType
        from src.level_up.data_snapshot.contracts import MarketSnapshot
        
        snapshot = MarketSnapshot(
            symbol="BTC/USDT",
            exchange=Exchange.BINANCE,
            market_type=MarketType.SPOT,
            timeframe="1h",
            regime_snapshot=None,
        )
        
        gate = MarketRegimeGate()
        decision = gate.evaluate_snapshot(snapshot)
        
        assert decision.allowed is False
        assert RegimeBlockReason.INSUFFICIENT_DATA in decision.block_reasons

