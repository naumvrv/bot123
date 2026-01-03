"""
MarketSnapshotBuilder — сборщик единого среза рынка.

Делает один сетевой сбор данных и строит MarketSnapshot,
который затем используется всеми downstream компонентами.
"""
from __future__ import annotations

import time
from datetime import datetime, UTC
from decimal import Decimal
from typing import TYPE_CHECKING

import pandas as pd

from src.analysis.regime_detector import detect_regime
from src.config import Exchange, MarketType, get_logger
from src.level_up.data_snapshot.contracts import MarketSnapshot

if TYPE_CHECKING:
    from src.data.collectors.base import BaseCollector
    from src.strategy.ml_engine import FeatureBuilder

logger = get_logger(__name__)


class MarketSnapshotBuilder:
    """
    Сборщик MarketSnapshot.
    
    Использует существующие коллекторы и FeatureBuilder,
    но гарантирует однократный сбор данных.
    """
    
    def __init__(
        self,
        collector: "BaseCollector",
        feature_builder: "FeatureBuilder | None" = None,
        min_candles: int = 210,  # EMA200 + buffer
    ) -> None:
        """
        Инициализировать builder.
        
        Args:
            collector: коллектор данных (Binance/Bybit/OKX)
            feature_builder: построитель фичей (опционально)
            min_candles: минимальное количество свечей для анализа
        """
        self._collector = collector
        self._feature_builder = feature_builder
        self._min_candles = min_candles
    
    async def build(
        self,
        symbol: str,
        timeframe: str,
        exchange: Exchange,
        market_type: MarketType,
        fetch_futures_data: bool = True,
    ) -> MarketSnapshot | None:
        """
        Собрать MarketSnapshot.
        
        Выполняет:
        1. Один fetch OHLCV
        2. Опционально fetch OI/Funding (для фьючерсов)
        3. Расчёт Regime
        4. Опционально расчёт Features
        
        Args:
            symbol: торговая пара
            timeframe: таймфрейм
            exchange: биржа
            market_type: тип рынка
            fetch_futures_data: загружать ли OI/Funding
            
        Returns:
            MarketSnapshot или None при ошибке
        """
        start_time = time.perf_counter()
        
        try:
            # 1. Fetch OHLCV (один раз)
            candles = await self._collector.fetch_ohlcv(
                symbol=symbol,
                timeframe=timeframe,
                market_type=market_type,
                limit=self._min_candles + 50,  # запас
            )
            
            if not candles or len(candles) < self._min_candles:
                logger.warning(
                    f"Insufficient data for {symbol} {timeframe}: "
                    f"got {len(candles) if candles else 0}, need {self._min_candles}"
                )
                return None
            
            # Преобразуем в DataFrame
            ohlcv_df = self._candles_to_df(candles)
            
            # 2. Fetch OI/Funding (если фьючерсы и запрошено)
            funding_rate: Decimal | None = None
            open_interest: Decimal | None = None
            
            if fetch_futures_data and market_type != MarketType.SPOT:
                try:
                    funding_rate = await self._collector.fetch_funding_rate(symbol, market_type)
                except Exception as e:
                    logger.debug(f"Failed to fetch funding rate for {symbol}: {e}")
                
                try:
                    open_interest = await self._collector.fetch_open_interest(symbol, market_type)
                except Exception as e:
                    logger.debug(f"Failed to fetch OI for {symbol}: {e}")
            
            # 3. Расчёт Regime
            regime_snapshot = None
            try:
                regime = detect_regime(ohlcv_df)
                regime_snapshot = regime.to_snapshot()
            except Exception as e:
                logger.warning(f"Failed to detect regime for {symbol}: {e}")
            
            # 4. Расчёт Features (если есть builder)
            features_snapshot = None
            if self._feature_builder is not None:
                try:
                    features_snapshot = self._feature_builder.build_snapshot(
                        df=ohlcv_df,
                        symbol=symbol,
                        timeframe=timeframe,
                    )
                except Exception as e:
                    logger.warning(f"Failed to build features for {symbol}: {e}")
            
            elapsed_ms = (time.perf_counter() - start_time) * 1000
            
            return MarketSnapshot(
                symbol=symbol,
                exchange=exchange,
                market_type=market_type,
                timeframe=timeframe,
                timestamp=datetime.now(UTC),
                ohlcv_df=ohlcv_df,
                regime_snapshot=regime_snapshot,
                features_snapshot=features_snapshot,
                funding_rate_last=funding_rate,
                open_interest_last=open_interest,
                data_source=f"collector:{self._collector.exchange_id}",
                collection_latency_ms=elapsed_ms,
            )
        
        except Exception as e:
            logger.error(f"Error building MarketSnapshot for {symbol} {timeframe}: {e}")
            return None
    
    def _candles_to_df(self, candles: list) -> pd.DataFrame:
        """Преобразовать список свечей в DataFrame."""
        data = []
        for candle in candles:
            data.append({
                "timestamp": candle.timestamp,
                "open": float(candle.open),
                "high": float(candle.high),
                "low": float(candle.low),
                "close": float(candle.close),
                "volume": float(candle.volume),
            })
        
        df = pd.DataFrame(data)
        if not df.empty:
            df = df.sort_values("timestamp").reset_index(drop=True)
        
        return df

