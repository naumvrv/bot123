"""
Анализ кросс-рыночных корреляций.

Отслеживает корреляции между:
- Криптовалютами (BTC dominance)
- Фондовым рынком (SPY, QQQ)
- Валютным рынком (DXY)
- Commodities (Gold)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import numpy as np
import pandas as pd

from src.config import Exchange, MarketType, get_logger
from src.data.collectors import get_collector

logger = get_logger(__name__)


@dataclass
class CrossMarketFeatures:
    """Кросс-рыночные фичи."""

    # Корреляции с BTC
    correlation_btc_24h: float  # корреляция за 24ч
    correlation_btc_7d: float  # корреляция за 7 дней

    # BTC dominance
    btc_dominance: float  # 0-1
    btc_dominance_change: float  # изменение за период

    # Корреляция с традиционными рынками (упрощённо)
    market_risk_on: float  # -1 (risk off) to 1 (risk on)

    # Relative strength
    relative_strength_btc: float  # сила относительно BTC
    relative_strength_eth: float  # сила относительно ETH

    # Market regime indicators
    crypto_market_trend: float  # -1 to 1

    timestamp: datetime = field(default_factory=datetime.utcnow)

    def to_dict(self) -> dict[str, float]:
        """Преобразовать в словарь."""
        return {
            "cm_corr_btc_24h": self.correlation_btc_24h,
            "cm_corr_btc_7d": self.correlation_btc_7d,
            "cm_btc_dominance": self.btc_dominance,
            "cm_btc_dom_change": self.btc_dominance_change,
            "cm_risk_on": self.market_risk_on,
            "cm_rs_btc": self.relative_strength_btc,
            "cm_rs_eth": self.relative_strength_eth,
            "cm_trend": self.crypto_market_trend,
        }

    def to_array(self) -> np.ndarray:
        """Преобразовать в numpy array."""
        return np.array([
            self.correlation_btc_24h,
            self.correlation_btc_7d,
            self.btc_dominance,
            self.btc_dominance_change,
            self.market_risk_on,
            self.relative_strength_btc,
            self.relative_strength_eth,
            self.crypto_market_trend,
        ])


class CrossMarketAnalyzer:
    """
    Анализатор кросс-рыночных корреляций.
    
    Использует данные с криптобирж для расчёта:
    - Корреляций между криптоактивами
    - Relative strength
    - Market trend indicators
    """

    def __init__(
        self,
        exchange: Exchange = Exchange.BINANCE,
        market_type: MarketType = MarketType.SPOT,
    ) -> None:
        self.exchange = exchange
        self.market_type = market_type
        self._cache: dict[str, pd.DataFrame] = {}

    async def calculate_features(
        self,
        symbol: str,
        lookback_hours: int = 168,  # 7 дней
    ) -> CrossMarketFeatures:
        """
        Рассчитать кросс-рыночные фичи.
        
        Args:
            symbol: торговая пара
            lookback_hours: период для расчёта
        
        Returns:
            CrossMarketFeatures
        """
        try:
            collector = get_collector(self.exchange)

            # Получаем данные для символа
            symbol_candles = await collector.fetch_ohlcv(
                symbol=symbol,
                timeframe="1h",
                market_type=self.market_type,
                limit=lookback_hours,
            )

            if len(symbol_candles) < 24:
                return self._create_neutral_features()

            # Получаем BTC для корреляций
            btc_candles = await collector.fetch_ohlcv(
                symbol="BTC/USDT",
                timeframe="1h",
                market_type=self.market_type,
                limit=lookback_hours,
            )

            # Получаем ETH для relative strength
            eth_candles = await collector.fetch_ohlcv(
                symbol="ETH/USDT",
                timeframe="1h",
                market_type=self.market_type,
                limit=lookback_hours,
            )

            # Преобразуем в Series
            symbol_returns = self._to_returns(symbol_candles)
            btc_returns = self._to_returns(btc_candles)
            eth_returns = self._to_returns(eth_candles)

            # Рассчитываем корреляции
            corr_btc_24h = self._rolling_correlation(symbol_returns, btc_returns, 24)
            corr_btc_7d = self._rolling_correlation(symbol_returns, btc_returns, min(168, len(symbol_returns)))

            # Relative strength
            rs_btc = self._relative_strength(symbol_returns, btc_returns)
            rs_eth = self._relative_strength(symbol_returns, eth_returns)

            # Market trend (среднее движение BTC)
            market_trend = btc_returns.tail(24).sum()  # 24h return
            market_trend = np.clip(market_trend * 10, -1, 1)  # Нормализуем

            # BTC dominance (упрощённо - соотношение объёмов)
            btc_vol = sum(float(c.volume) for c in btc_candles[-24:])
            eth_vol = sum(float(c.volume) for c in eth_candles[-24:]) if eth_candles else 1

            btc_dominance = btc_vol / (btc_vol + eth_vol) if (btc_vol + eth_vol) > 0 else 0.5

            # Risk on/off (упрощённо по BTC тренду)
            risk_on = float(np.sign(btc_returns.tail(24).mean()))

            return CrossMarketFeatures(
                correlation_btc_24h=corr_btc_24h,
                correlation_btc_7d=corr_btc_7d,
                btc_dominance=btc_dominance,
                btc_dominance_change=0.0,  # Требует исторические данные
                market_risk_on=risk_on,
                relative_strength_btc=rs_btc,
                relative_strength_eth=rs_eth,
                crypto_market_trend=float(market_trend),
            )

        except Exception as e:
            logger.warning(f"Error calculating cross-market features: {e}")
            return self._create_neutral_features()

    def _to_returns(self, candles: list) -> pd.Series:
        """Преобразовать свечи в returns."""
        if not candles:
            return pd.Series(dtype=float)

        closes = pd.Series([float(c.close) for c in candles])
        returns = closes.pct_change().dropna()
        return returns

    def _rolling_correlation(
        self,
        series1: pd.Series,
        series2: pd.Series,
        window: int,
    ) -> float:
        """Рассчитать скользящую корреляцию."""
        if len(series1) < window or len(series2) < window:
            return 0.0

        # Выравниваем длины
        min_len = min(len(series1), len(series2))
        s1 = series1.tail(min_len).values
        s2 = series2.tail(min_len).values

        if len(s1) < 2:
            return 0.0

        # Pearson correlation
        corr = np.corrcoef(s1[-window:], s2[-window:])[0, 1]

        if np.isnan(corr):
            return 0.0

        return float(corr)

    def _relative_strength(
        self,
        symbol_returns: pd.Series,
        benchmark_returns: pd.Series,
    ) -> float:
        """
        Рассчитать relative strength.
        
        RS > 0: символ сильнее benchmark
        RS < 0: символ слабее benchmark
        """
        if len(symbol_returns) < 24 or len(benchmark_returns) < 24:
            return 0.0

        symbol_perf = symbol_returns.tail(24).sum()
        benchmark_perf = benchmark_returns.tail(24).sum()

        rs = symbol_perf - benchmark_perf

        # Нормализуем
        return float(np.clip(rs * 10, -1, 1))

    def _create_neutral_features(self) -> CrossMarketFeatures:
        """Создать нейтральные фичи."""
        return CrossMarketFeatures(
            correlation_btc_24h=0.5,
            correlation_btc_7d=0.5,
            btc_dominance=0.5,
            btc_dominance_change=0.0,
            market_risk_on=0.0,
            relative_strength_btc=0.0,
            relative_strength_eth=0.0,
            crypto_market_trend=0.0,
        )


async def calculate_cross_market_features(
    symbol: str,
    exchange: Exchange = Exchange.BINANCE,
    market_type: MarketType = MarketType.SPOT,
    lookback_hours: int = 168,
) -> CrossMarketFeatures:
    """
    Удобная функция для расчёта кросс-рыночных фичей.
    
    Args:
        symbol: торговая пара
        exchange: биржа
        market_type: тип рынка
        lookback_hours: период
    
    Returns:
        CrossMarketFeatures
    """
    analyzer = CrossMarketAnalyzer(exchange, market_type)
    return await analyzer.calculate_features(symbol, lookback_hours)





