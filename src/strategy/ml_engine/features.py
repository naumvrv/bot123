"""
Feature engineering строго по ТЗ.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import numpy as np
import pandas as pd

from src.analysis.indicators.core import (
    calculate_adx,
    calculate_atr,
    calculate_candle_body_ratio,
    calculate_ema,
    calculate_percentile,
    calculate_rsi,
    calculate_slope,
    calculate_volume_ma,
    detect_break_of_structure,
    detect_higher_highs_lows,
)
from src.analysis.regime_detector.detector import RegimeDetectionConfig
from src.config import (
    FEATURE_NAMES,
    MAJOR_ALTS,
    TIMEFRAME_ID_MAP,
    IndicatorConfig,
    SymbolGroup,
    TradingSession,
    get_logger,
)

logger = get_logger(__name__)


@dataclass
class FeaturesSnapshot:
    """Снимок всех фич для одного момента времени."""

    timestamp: datetime
    symbol: str
    timeframe: str

    # Trend & Structure
    ema_50_200_ratio: float
    price_ema50_dist: float
    ema50_slope: float
    ema200_slope: float
    hh_hl_flag: int
    bos_flag: int

    # Momentum & Volatility
    rsi_norm: float
    atr_norm: float
    atr_percentile: float
    candle_body_ratio: float

    # Volume & Liquidity
    vol_ratio: float
    vol_delta: float
    oi_change: float
    funding_rate: float

    # Market Regime
    regime_trend: int  # 1=up, -1=down, 0=range
    regime_vol: int  # 1=high, -1=low, 0=normal
    trend_strength: float

    # Context
    timeframe_id: int
    session_id: int
    symbol_group: int

    def to_dict(self) -> dict[str, Any]:
        """Преобразовать в словарь."""
        return {
            "timestamp": self.timestamp.isoformat(),
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "ema_50_200_ratio": self.ema_50_200_ratio,
            "price_ema50_dist": self.price_ema50_dist,
            "ema50_slope": self.ema50_slope,
            "ema200_slope": self.ema200_slope,
            "hh_hl_flag": self.hh_hl_flag,
            "bos_flag": self.bos_flag,
            "rsi_norm": self.rsi_norm,
            "atr_norm": self.atr_norm,
            "atr_percentile": self.atr_percentile,
            "candle_body_ratio": self.candle_body_ratio,
            "vol_ratio": self.vol_ratio,
            "vol_delta": self.vol_delta,
            "oi_change": self.oi_change,
            "funding_rate": self.funding_rate,
            "regime_trend": self.regime_trend,
            "regime_vol": self.regime_vol,
            "trend_strength": self.trend_strength,
            "timeframe_id": self.timeframe_id,
            "session_id": self.session_id,
            "symbol_group": self.symbol_group,
        }

    def to_array(self) -> np.ndarray:
        """Преобразовать в numpy array для ML."""
        return np.array([
            self.ema_50_200_ratio,
            self.price_ema50_dist,
            self.ema50_slope,
            self.ema200_slope,
            self.hh_hl_flag,
            self.bos_flag,
            self.rsi_norm,
            self.atr_norm,
            self.atr_percentile,
            self.candle_body_ratio,
            self.vol_ratio,
            self.vol_delta,
            self.oi_change,
            self.funding_rate,
            self.regime_trend,
            self.regime_vol,
            self.trend_strength,
            self.timeframe_id,
            self.session_id,
            self.symbol_group,
        ])


class FeatureBuilder:
    """Построитель фич из OHLCV данных."""

    def __init__(self, regime_config: RegimeDetectionConfig | None = None) -> None:
        self.config = IndicatorConfig
        self.regime_config = regime_config or RegimeDetectionConfig.from_settings()

    def build_features(
        self,
        df: pd.DataFrame,
        symbol: str,
        timeframe: str,
        oi_series: pd.Series | None = None,
        funding_series: pd.Series | None = None,
    ) -> pd.DataFrame:
        """
        Построить все фичи для DataFrame.

        Args:
            df: DataFrame с колонками: timestamp, open, high, low, close, volume
            symbol: торговая пара
            timeframe: таймфрейм
            oi_series: Open Interest (опционально)
            funding_series: Funding Rate (опционально)

        Returns:
            DataFrame с добавленными фичами
        """
        df = df.copy()

        # Базовые индикаторы
        df["ema50"] = calculate_ema(df["close"], self.config.EMA_FAST)
        df["ema200"] = calculate_ema(df["close"], self.config.EMA_SLOW)
        df["atr"] = calculate_atr(df["high"], df["low"], df["close"], self.config.ATR_PERIOD)
        df["rsi"] = calculate_rsi(df["close"], self.config.RSI_PERIOD)
        df["adx"] = calculate_adx(df["high"], df["low"], df["close"], self.config.ADX_PERIOD)
        df["volume_ma"] = calculate_volume_ma(df["volume"], self.config.VOLUME_MA_PERIOD)

        # Trend & Structure features
        df["ema_50_200_ratio"] = df["ema50"] / df["ema200"].replace(0, np.nan)
        df["price_ema50_dist"] = (df["close"] - df["ema50"]) / df["close"].replace(0, np.nan)
        df["ema50_slope"] = calculate_slope(df["ema50"], self.config.SLOPE_PERIOD)
        df["ema200_slope"] = calculate_slope(df["ema200"], self.config.SLOPE_PERIOD)
        df["hh_hl_flag"] = detect_higher_highs_lows(df["high"], df["low"])
        df["bos_flag"] = detect_break_of_structure(df["close"], df["high"], df["low"])

        # Momentum & Volatility features
        df["rsi_norm"] = df["rsi"] / 100
        df["atr_norm"] = df["atr"] / df["close"].replace(0, np.nan)
        df["atr_percentile"] = calculate_percentile(df["atr"], window=100) / 100
        df["candle_body_ratio"] = calculate_candle_body_ratio(
            df["open"], df["close"], df["high"], df["low"]
        )

        # Volume & Liquidity features
        df["vol_ratio"] = df["volume"] / df["volume_ma"].replace(0, np.nan)
        df["vol_delta"] = df["volume"].diff() / df["volume"].shift(1).replace(0, np.nan)

        # OI и Funding
        if oi_series is not None and len(oi_series) == len(df):
            df["oi_change"] = oi_series.diff() / oi_series.shift(1).replace(0, np.nan)
        else:
            df["oi_change"] = 0.0

        if funding_series is not None and len(funding_series) == len(df):
            df["funding_rate"] = funding_series
        else:
            df["funding_rate"] = 0.0

        # Market Regime features
        df["regime_trend"] = self._detect_trend_regime(df)
        df["regime_vol"] = self._detect_volatility_regime(df)
        df["trend_strength"] = df["adx"] / 100

        # Context features
        df["timeframe_id"] = TIMEFRAME_ID_MAP.get(timeframe, 0)
        df["session_id"] = df["timestamp"].apply(self._get_session_id) if "timestamp" in df else 0
        df["symbol_group"] = self._get_symbol_group(symbol)

        # Заполняем NaN
        df = df.fillna(0)

        return df

    def build_snapshot(
        self,
        df: pd.DataFrame,
        symbol: str,
        timeframe: str,
        oi_series: pd.Series | None = None,
        funding_series: pd.Series | None = None,
    ) -> FeaturesSnapshot | None:
        """
        Построить снимок фич для последней свечи.

        Args:
            df: DataFrame с OHLCV
            symbol: торговая пара
            timeframe: таймфрейм
            oi_series: Open Interest
            funding_series: Funding Rate

        Returns:
            FeaturesSnapshot или None если недостаточно данных
        """
        if len(df) < self.config.EMA_SLOW + 10:
            logger.warning(f"Not enough data for features: {len(df)} rows")
            return None

        features_df = self.build_features(df, symbol, timeframe, oi_series, funding_series)

        last = features_df.iloc[-1]

        return FeaturesSnapshot(
            timestamp=last.get("timestamp", datetime.now(UTC)),
            symbol=symbol,
            timeframe=timeframe,
            ema_50_200_ratio=float(last["ema_50_200_ratio"]),
            price_ema50_dist=float(last["price_ema50_dist"]),
            ema50_slope=float(last["ema50_slope"]),
            ema200_slope=float(last["ema200_slope"]),
            hh_hl_flag=int(last["hh_hl_flag"]),
            bos_flag=int(last["bos_flag"]),
            rsi_norm=float(last["rsi_norm"]),
            atr_norm=float(last["atr_norm"]),
            atr_percentile=float(last["atr_percentile"]),
            candle_body_ratio=float(last["candle_body_ratio"]),
            vol_ratio=float(last["vol_ratio"]),
            vol_delta=float(last["vol_delta"]),
            oi_change=float(last["oi_change"]),
            funding_rate=float(last["funding_rate"]),
            regime_trend=int(last["regime_trend"]),
            regime_vol=int(last["regime_vol"]),
            trend_strength=float(last["trend_strength"]),
            timeframe_id=int(last["timeframe_id"]),
            session_id=int(last["session_id"]),
            symbol_group=int(last["symbol_group"]),
        )

    def _detect_trend_regime(self, df: pd.DataFrame) -> pd.Series:
        """
        Determine trend: 1=up, -1=down, 0=range.
        
        Uses thresholds from RegimeDetectionConfig for consistency.
        """
        ema_ratio = df["ema_50_200_ratio"]
        adx = df["adx"]
        adx_threshold = self.regime_config.adx_trend_threshold

        # Trend up: EMA50 > EMA200 and ADX > threshold
        up = (ema_ratio > 1.0) & (adx > adx_threshold)
        # Trend down: EMA50 < EMA200 and ADX > threshold
        down = (ema_ratio < 1.0) & (adx > adx_threshold)

        result = pd.Series(0, index=df.index)
        result[up] = 1
        result[down] = -1

        return result

    def _detect_volatility_regime(self, df: pd.DataFrame) -> pd.Series:
        """
        Determine volatility: 1=high, -1=low, 0=normal.
        
        Uses thresholds from RegimeDetectionConfig for consistency.
        Note: atr_percentile in df is normalized to 0-1 range,
        while config thresholds are in 0-100 range.
        """
        atr_pct = df["atr_percentile"]
        high_threshold = self.regime_config.atr_high_vol_percentile / 100.0
        low_threshold = self.regime_config.atr_low_vol_percentile / 100.0

        result = pd.Series(0, index=df.index)
        result[atr_pct > high_threshold] = 1  # High volatility
        result[atr_pct < low_threshold] = -1  # Low volatility

        return result

    def _get_session_id(self, ts: datetime) -> int:
        """Определить торговую сессию по времени UTC."""
        hour = ts.hour

        # Asia: 0-8 UTC
        if 0 <= hour < 8:
            return TradingSession.ASIA
        # London: 8-14 UTC
        elif 8 <= hour < 14:
            return TradingSession.LONDON
        # New York: 14-21 UTC
        elif 14 <= hour < 21:
            return TradingSession.NEW_YORK
        # Overlap / после закрытия NY
        else:
            return TradingSession.OVERLAP

    def _get_symbol_group(self, symbol: str) -> int:
        """Определить группу символа."""
        base = symbol.split("/")[0].upper() if "/" in symbol else symbol.upper()

        if base == "BTC":
            return SymbolGroup.BTC
        elif base == "ETH":
            return SymbolGroup.ETH
        elif base in MAJOR_ALTS:
            return SymbolGroup.MAJOR_ALT
        else:
            return SymbolGroup.ALT


def get_feature_names() -> list[str]:
    """Получить список имён фич в правильном порядке."""
    return FEATURE_NAMES

