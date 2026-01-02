"""
Multi-Timeframe Feature Fusion.

Строит фичи сразу с нескольких таймфреймов
и объединяет их для более полной картины рынка.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import numpy as np
import pandas as pd

from src.config import Exchange, IndicatorConfig, MarketType, get_logger
from src.data.collectors import get_collector
from src.strategy.ml_engine.features import FeatureBuilder, FeaturesSnapshot

logger = get_logger(__name__)


@dataclass
class MultiTFSnapshot:
    """
    Снимок фичей с нескольких таймфреймов.
    
    Содержит:
    - Фичи для каждого TF
    - Cross-TF фичи (тренды, дивергенции)
    - Агрегированные фичи
    """

    # Фичи по таймфреймам
    tf_features: dict[str, FeaturesSnapshot]

    # Cross-TF фичи
    trend_alignment: float  # 0-1, насколько тренды совпадают
    momentum_alignment: float  # 0-1, RSI согласованность
    volatility_alignment: float  # 0-1, волатильность согласована

    # Дивергенции
    price_momentum_divergence: float  # цена vs momentum
    tf_divergence: float  # divergence между TF

    # Агрегированные
    combined_trend: float  # -1 to 1
    combined_volatility: float  # 0 to 1
    combined_momentum: float  # -1 to 1

    # Мета
    primary_timeframe: str
    timestamp: datetime = field(default_factory=datetime.utcnow)

    def to_dict(self) -> dict[str, float]:
        """Преобразовать все фичи в плоский словарь."""
        result = {}

        # Фичи по таймфреймам
        for tf, snapshot in self.tf_features.items():
            tf_dict = snapshot.to_dict()
            for key, value in tf_dict.items():
                result[f"{tf}_{key}"] = value

        # Cross-TF фичи
        result["mtf_trend_alignment"] = self.trend_alignment
        result["mtf_momentum_alignment"] = self.momentum_alignment
        result["mtf_volatility_alignment"] = self.volatility_alignment
        result["mtf_price_mom_div"] = self.price_momentum_divergence
        result["mtf_tf_divergence"] = self.tf_divergence
        result["mtf_combined_trend"] = self.combined_trend
        result["mtf_combined_vol"] = self.combined_volatility
        result["mtf_combined_mom"] = self.combined_momentum

        return result

    def to_array(self) -> np.ndarray:
        """Преобразовать в numpy array."""
        arrays = []

        # Фичи по таймфреймам
        for tf in sorted(self.tf_features.keys()):
            arrays.append(self.tf_features[tf].to_array())

        # Cross-TF фичи
        cross_tf = np.array([
            self.trend_alignment,
            self.momentum_alignment,
            self.volatility_alignment,
            self.price_momentum_divergence,
            self.tf_divergence,
            self.combined_trend,
            self.combined_volatility,
            self.combined_momentum,
        ])
        arrays.append(cross_tf)

        return np.concatenate(arrays)

    def get_primary_features(self) -> FeaturesSnapshot | None:
        """Получить фичи основного таймфрейма."""
        return self.tf_features.get(self.primary_timeframe)


class MultiTimeframeFeatureBuilder:
    """
    Строит фичи с нескольких таймфреймов.
    
    Собирает данные со всех TF, строит фичи,
    и объединяет их в единый вектор.
    """

    # Поддерживаемые таймфреймы (от меньшего к большему)
    TIMEFRAMES = ["5m", "15m", "1h", "4h", "1d"]

    # Веса для агрегации (больший TF = больший вес)
    TF_WEIGHTS = {
        "5m": 0.1,
        "15m": 0.15,
        "1h": 0.25,
        "4h": 0.25,
        "1d": 0.25,
    }

    def __init__(
        self,
        timeframes: list[str] | None = None,
        primary_timeframe: str = "1h",
    ) -> None:
        self.timeframes = timeframes or self.TIMEFRAMES
        self.primary_timeframe = primary_timeframe
        self.feature_builder = FeatureBuilder()

    async def build_multi_tf_features(
        self,
        symbol: str,
        exchange: Exchange,
        market_type: MarketType,
    ) -> MultiTFSnapshot | None:
        """
        Собрать и построить фичи для всех таймфреймов.
        
        Args:
            symbol: торговая пара
            exchange: биржа
            market_type: тип рынка
        
        Returns:
            MultiTFSnapshot или None
        """
        collector = get_collector(exchange)
        tf_features: dict[str, FeaturesSnapshot] = {}
        tf_data: dict[str, pd.DataFrame] = {}

        # 1. Собираем данные со всех TF
        for tf in self.timeframes:
            try:
                candles = await collector.fetch_ohlcv(
                    symbol=symbol,
                    timeframe=tf,
                    market_type=market_type,
                    limit=IndicatorConfig.EMA_SLOW + 50,
                )

                if len(candles) < IndicatorConfig.EMA_SLOW + 10:
                    logger.warning(f"Not enough data for {symbol} {tf}")
                    continue

                df = pd.DataFrame([
                    {
                        "timestamp": c.timestamp,
                        "open": float(c.open),
                        "high": float(c.high),
                        "low": float(c.low),
                        "close": float(c.close),
                        "volume": float(c.volume),
                    }
                    for c in candles
                ])

                tf_data[tf] = df

            except Exception as e:
                logger.warning(f"Error fetching {symbol} {tf}: {e}")
                continue

        if not tf_data:
            logger.warning(f"No data collected for {symbol}")
            return None

        # 2. Строим фичи для каждого TF
        for tf, df in tf_data.items():
            snapshot = self.feature_builder.build_snapshot(df, symbol, tf)
            if snapshot is not None:
                tf_features[tf] = snapshot

        if not tf_features:
            return None

        # 3. Рассчитываем cross-TF фичи
        cross_tf = self._calculate_cross_tf_features(tf_features)

        return MultiTFSnapshot(
            tf_features=tf_features,
            primary_timeframe=self.primary_timeframe,
            **cross_tf,
        )

    def _calculate_cross_tf_features(
        self,
        tf_features: dict[str, FeaturesSnapshot],
    ) -> dict[str, float]:
        """
        Рассчитать кросс-таймфреймовые фичи.
        
        Анализирует согласованность сигналов между TF.
        """
        if not tf_features:
            return self._neutral_cross_tf()

        # Собираем метрики по TF
        trends = []
        rsis = []
        vols = []
        weights = []

        for tf, snapshot in tf_features.items():
            weight = self.TF_WEIGHTS.get(tf, 0.2)
            weights.append(weight)

            trends.append(snapshot.regime_trend)
            rsis.append(snapshot.rsi_norm)
            vols.append(snapshot.atr_norm)

        trends = np.array(trends)
        rsis = np.array(rsis)
        vols = np.array(vols)
        weights = np.array(weights)
        weights = weights / weights.sum()  # Нормализуем

        # Trend alignment: насколько все TF согласны по тренду
        trend_signs = np.sign(trends)
        trend_alignment = np.abs(trend_signs.mean())  # 0 если разнонаправленные, 1 если все одинаковые

        # Momentum alignment: RSI согласованность
        rsi_std = np.std(rsis)
        momentum_alignment = 1 - min(rsi_std * 2, 1)  # Меньше std = больше alignment

        # Volatility alignment
        vol_std = np.std(vols)
        volatility_alignment = 1 - min(vol_std * 2, 1)

        # Divergence между TF
        if len(trends) > 1:
            tf_divergence = np.std(trends)
        else:
            tf_divergence = 0.0

        # Price-momentum divergence (упрощённо)
        combined_trend = np.average(trends, weights=weights)
        combined_momentum = np.average(rsis, weights=weights) * 2 - 1  # Нормализуем к [-1, 1]

        price_mom_div = np.abs(combined_trend - combined_momentum) / 2

        # Combined metrics
        combined_volatility = np.average(vols, weights=weights)

        return {
            "trend_alignment": float(trend_alignment),
            "momentum_alignment": float(momentum_alignment),
            "volatility_alignment": float(volatility_alignment),
            "price_momentum_divergence": float(price_mom_div),
            "tf_divergence": float(tf_divergence),
            "combined_trend": float(combined_trend),
            "combined_volatility": float(combined_volatility),
            "combined_momentum": float(combined_momentum),
        }

    def _neutral_cross_tf(self) -> dict[str, float]:
        """Нейтральные cross-TF фичи."""
        return {
            "trend_alignment": 0.5,
            "momentum_alignment": 0.5,
            "volatility_alignment": 0.5,
            "price_momentum_divergence": 0.0,
            "tf_divergence": 0.0,
            "combined_trend": 0.0,
            "combined_volatility": 0.5,
            "combined_momentum": 0.0,
        }

    def build_from_dataframes(
        self,
        tf_data: dict[str, pd.DataFrame],
        symbol: str,
    ) -> MultiTFSnapshot | None:
        """
        Построить фичи из готовых DataFrames.
        
        Полезно для backtesting когда данные уже загружены.
        
        Args:
            tf_data: словарь {timeframe: DataFrame}
            symbol: торговая пара
        
        Returns:
            MultiTFSnapshot или None
        """
        tf_features: dict[str, FeaturesSnapshot] = {}

        for tf, df in tf_data.items():
            if len(df) < IndicatorConfig.EMA_SLOW + 10:
                continue

            snapshot = self.feature_builder.build_snapshot(df, symbol, tf)
            if snapshot is not None:
                tf_features[tf] = snapshot

        if not tf_features:
            return None

        cross_tf = self._calculate_cross_tf_features(tf_features)

        return MultiTFSnapshot(
            tf_features=tf_features,
            primary_timeframe=self.primary_timeframe,
            **cross_tf,
        )


async def build_multi_tf_snapshot(
    symbol: str,
    exchange: Exchange = Exchange.BINANCE,
    market_type: MarketType = MarketType.SPOT,
    timeframes: list[str] | None = None,
    primary_timeframe: str = "1h",
) -> MultiTFSnapshot | None:
    """
    Удобная функция для построения multi-TF фичей.
    
    Args:
        symbol: торговая пара
        exchange: биржа
        market_type: тип рынка
        timeframes: список таймфреймов
        primary_timeframe: основной таймфрейм
    
    Returns:
        MultiTFSnapshot или None
    """
    builder = MultiTimeframeFeatureBuilder(
        timeframes=timeframes,
        primary_timeframe=primary_timeframe,
    )
    return await builder.build_multi_tf_features(symbol, exchange, market_type)





