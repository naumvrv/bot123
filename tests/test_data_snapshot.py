"""
Тесты для модуля Data Snapshot.

Проверяют:
- Контракт MarketSnapshot
- MarketSnapshotBuilder
"""
from __future__ import annotations

from datetime import datetime, UTC
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import numpy as np
import pandas as pd
import pytest

from src.config import Exchange, MarketType
from src.level_up.data_snapshot.contracts import MarketSnapshot


class TestMarketSnapshotContract:
    """Тесты контракта MarketSnapshot."""
    
    def test_create_minimal_snapshot(self) -> None:
        """Тест: создание минимального снапшота."""
        snapshot = MarketSnapshot(
            symbol="BTC/USDT",
            exchange=Exchange.BINANCE,
            market_type=MarketType.SPOT,
            timeframe="1h",
        )
        
        assert snapshot.symbol == "BTC/USDT"
        assert snapshot.exchange == Exchange.BINANCE
        assert snapshot.market_type == MarketType.SPOT
        assert snapshot.timeframe == "1h"
        assert snapshot.ohlcv_rows == 0
        assert not snapshot.has_regime
        assert not snapshot.has_features
        assert not snapshot.has_futures_data
    
    def test_create_full_snapshot(self) -> None:
        """Тест: создание полного снапшота с данными."""
        df = pd.DataFrame({
            "timestamp": pd.date_range("2024-01-01", periods=100, freq="1h"),
            "open": np.random.uniform(40000, 50000, 100),
            "high": np.random.uniform(40000, 50000, 100),
            "low": np.random.uniform(40000, 50000, 100),
            "close": np.random.uniform(40000, 50000, 100),
            "volume": np.random.uniform(100, 1000, 100),
        })
        
        # Mock RegimeSnapshot
        regime_mock = MagicMock()
        regime_mock.trend = "UP"
        
        snapshot = MarketSnapshot(
            symbol="BTC/USDT",
            exchange=Exchange.BINANCE,
            market_type=MarketType.USDT_M,
            timeframe="1h",
            ohlcv_df=df,
            regime_snapshot=regime_mock,
            funding_rate_last=Decimal("0.0001"),
            open_interest_last=Decimal("1000000"),
        )
        
        assert snapshot.ohlcv_rows == 100
        assert snapshot.has_regime
        assert snapshot.has_futures_data
        assert snapshot.last_close is not None
    
    def test_snapshot_is_immutable(self) -> None:
        """Тест: снапшот неизменяемый (frozen)."""
        snapshot = MarketSnapshot(
            symbol="BTC/USDT",
            exchange=Exchange.BINANCE,
            market_type=MarketType.SPOT,
            timeframe="1h",
        )
        
        with pytest.raises(Exception):  # FrozenInstanceError
            snapshot.symbol = "ETH/USDT"  # type: ignore
    
    def test_to_dict(self) -> None:
        """Тест: преобразование в словарь."""
        snapshot = MarketSnapshot(
            symbol="ETH/USDT",
            exchange=Exchange.BINANCE,
            market_type=MarketType.SPOT,
            timeframe="4h",
            funding_rate_last=Decimal("0.0002"),
        )
        
        d = snapshot.to_dict()
        
        assert d["symbol"] == "ETH/USDT"
        assert d["timeframe"] == "4h"
        assert d["funding_rate_last"] == "0.0002"
        assert "ohlcv_rows" in d


class TestMarketSnapshotBuilder:
    """Тесты MarketSnapshotBuilder."""
    
    @pytest.fixture
    def mock_collector(self) -> MagicMock:
        """Создать mock коллектора."""
        collector = MagicMock()
        collector.exchange_id = "binance"
        
        # Mock candles
        candles = []
        for i in range(250):
            candle = MagicMock()
            candle.timestamp = datetime(2024, 1, 1, i % 24, 0, 0, tzinfo=UTC)
            candle.open = Decimal("50000") + Decimal(str(i))
            candle.high = Decimal("50100") + Decimal(str(i))
            candle.low = Decimal("49900") + Decimal(str(i))
            candle.close = Decimal("50050") + Decimal(str(i))
            candle.volume = Decimal("100")
            candles.append(candle)
        
        collector.fetch_ohlcv = AsyncMock(return_value=candles)
        collector.fetch_funding_rate = AsyncMock(return_value=Decimal("0.0001"))
        collector.fetch_open_interest = AsyncMock(return_value=Decimal("5000000"))
        
        return collector
    
    @pytest.fixture
    def mock_feature_builder(self) -> MagicMock:
        """Создать mock FeatureBuilder."""
        builder = MagicMock()
        
        features_mock = MagicMock()
        features_mock.to_array.return_value = np.zeros(20)
        builder.build_snapshot.return_value = features_mock
        
        return builder
    
    @pytest.mark.asyncio
    async def test_build_snapshot_spot(
        self,
        mock_collector: MagicMock,
        mock_feature_builder: MagicMock,
    ) -> None:
        """Тест: сборка снапшота для спота."""
        from src.level_up.data_snapshot.builder import MarketSnapshotBuilder
        
        builder = MarketSnapshotBuilder(
            collector=mock_collector,
            feature_builder=mock_feature_builder,
        )
        
        snapshot = await builder.build(
            symbol="BTC/USDT",
            timeframe="1h",
            exchange=Exchange.BINANCE,
            market_type=MarketType.SPOT,
        )
        
        assert snapshot is not None
        assert snapshot.symbol == "BTC/USDT"
        assert snapshot.ohlcv_rows == 250
        assert snapshot.has_regime  # detect_regime вызывается
        assert snapshot.has_features
        # Для спота OI/Funding не запрашиваются
        assert snapshot.funding_rate_last is None
        assert snapshot.open_interest_last is None
    
    @pytest.mark.asyncio
    async def test_build_snapshot_futures(
        self,
        mock_collector: MagicMock,
        mock_feature_builder: MagicMock,
    ) -> None:
        """Тест: сборка снапшота для фьючерсов."""
        from src.level_up.data_snapshot.builder import MarketSnapshotBuilder
        
        builder = MarketSnapshotBuilder(
            collector=mock_collector,
            feature_builder=mock_feature_builder,
        )
        
        snapshot = await builder.build(
            symbol="BTC/USDT",
            timeframe="1h",
            exchange=Exchange.BINANCE,
            market_type=MarketType.USDT_M,
            fetch_futures_data=True,
        )
        
        assert snapshot is not None
        assert snapshot.has_futures_data
        assert snapshot.funding_rate_last == Decimal("0.0001")
        assert snapshot.open_interest_last == Decimal("5000000")
    
    @pytest.mark.asyncio
    async def test_build_returns_none_on_insufficient_data(
        self,
        mock_collector: MagicMock,
    ) -> None:
        """Тест: возврат None при недостатке данных."""
        from src.level_up.data_snapshot.builder import MarketSnapshotBuilder
        
        # Мало свечей
        mock_collector.fetch_ohlcv = AsyncMock(return_value=[])
        
        builder = MarketSnapshotBuilder(collector=mock_collector)
        
        snapshot = await builder.build(
            symbol="BTC/USDT",
            timeframe="1h",
            exchange=Exchange.BINANCE,
            market_type=MarketType.SPOT,
        )
        
        assert snapshot is None
    
    @pytest.mark.asyncio
    async def test_single_fetch_call(
        self,
        mock_collector: MagicMock,
        mock_feature_builder: MagicMock,
    ) -> None:
        """Тест: OHLCV запрашивается только один раз."""
        from src.level_up.data_snapshot.builder import MarketSnapshotBuilder
        
        builder = MarketSnapshotBuilder(
            collector=mock_collector,
            feature_builder=mock_feature_builder,
        )
        
        await builder.build(
            symbol="BTC/USDT",
            timeframe="1h",
            exchange=Exchange.BINANCE,
            market_type=MarketType.SPOT,
        )
        
        # fetch_ohlcv должен вызываться ровно 1 раз
        assert mock_collector.fetch_ohlcv.call_count == 1

