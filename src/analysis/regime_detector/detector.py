"""
Market regime detection.

Level 1 of the analytical model per spec:
- Trend Up / Trend Down / Range
- High Volatility / Low Volatility

Tools:
- EMA 200
- ADX
- ATR percentile

Note: This module provides FACTS only.
Decision logic (is_tradeable, etc.) belongs in strategy/signals layer.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from src.analysis.contracts import RegimeSnapshot
from src.analysis.indicators.core import (
    calculate_adx,
    calculate_atr,
    calculate_ema,
    calculate_percentile,
)
from src.config import (
    IndicatorConfig,
    RegimeTrend,
    RegimeVolatility,
    get_logger,
    get_settings,
)

logger = get_logger(__name__)


@dataclass
class RegimeDetectionConfig:
    """Configuration for regime detection thresholds."""
    
    adx_trend_threshold: float = 25.0
    atr_high_vol_percentile: float = 75.0
    atr_low_vol_percentile: float = 25.0
    ema_fast: int = 50
    ema_slow: int = 200
    adx_period: int = 14
    atr_period: int = 14
    
    @classmethod
    def from_settings(cls) -> "RegimeDetectionConfig":
        """Create from application settings."""
        settings = get_settings()
        return cls(
            adx_trend_threshold=settings.adx_trend_threshold,
            atr_high_vol_percentile=settings.atr_high_vol_percentile,
            atr_low_vol_percentile=settings.atr_low_vol_percentile,
            ema_fast=IndicatorConfig.EMA_FAST,
            ema_slow=IndicatorConfig.EMA_SLOW,
            adx_period=IndicatorConfig.ADX_PERIOD,
            atr_period=IndicatorConfig.ATR_PERIOD,
        )


# Legacy Regime class for backwards compatibility
# New code should use RegimeSnapshot from contracts.py
@dataclass
class Regime:
    """
    Market regime (legacy class).
    
    DEPRECATED: Use RegimeSnapshot from src.analysis.contracts for new code.
    This class is kept for backwards compatibility.
    """
    
    trend: RegimeTrend
    volatility: RegimeVolatility
    
    # Numeric scores for features
    trend_score: float  # -1 to 1 (down to up)
    volatility_score: float  # 0 to 1 (low to high)
    trend_strength: float  # 0 to 1 (ADX normalized)
    
    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "trend": self.trend.value,
            "volatility": self.volatility.value,
            "trend_score": self.trend_score,
            "volatility_score": self.volatility_score,
            "trend_strength": self.trend_strength,
        }
    
    def to_snapshot(self) -> RegimeSnapshot:
        """Convert to new RegimeSnapshot."""
        return RegimeSnapshot(
            trend=self.trend,
            volatility=self.volatility,
            trend_score=self.trend_score,
            volatility_score=self.volatility_score,
            trend_strength=self.trend_strength,
        )


class EmaAdxAtrRegimeDetector:
    """
    Regime detector using EMA, ADX and ATR.
    
    Implements the standard regime detection per spec.
    Returns FACTS only - no decision methods.
    """
    
    def __init__(self, config: RegimeDetectionConfig | None = None) -> None:
        self.config = config or RegimeDetectionConfig.from_settings()
    
    def detect(self, df: pd.DataFrame) -> RegimeSnapshot:
        """
        Detect market regime.
        
        Args:
            df: DataFrame with columns: open, high, low, close, volume
            
        Returns:
            RegimeSnapshot with regime classification and scores
            
        Raises:
            ValueError: if insufficient data
        """
        min_required = self.config.ema_slow + 10
        if len(df) < min_required:
            raise ValueError(f"Insufficient data: need {min_required}, got {len(df)}")
        
        # Calculate indicators
        close = df["close"]
        high = df["high"]
        low = df["low"]
        
        ema_fast = calculate_ema(close, self.config.ema_fast)
        ema_slow = calculate_ema(close, self.config.ema_slow)
        adx = calculate_adx(high, low, close, self.config.adx_period)
        atr = calculate_atr(high, low, close, self.config.atr_period)
        atr_percentile = calculate_percentile(atr, window=100)
        
        # Get last values
        current_price = close.iloc[-1]
        current_ema_fast = ema_fast.iloc[-1]
        current_ema_slow = ema_slow.iloc[-1]
        current_adx = adx.iloc[-1]
        current_atr_pct = atr_percentile.iloc[-1]
        
        # Calculate EMA ratio
        ema_ratio = current_ema_fast / current_ema_slow if current_ema_slow != 0 else 1.0
        price_above_ema_slow = current_price > current_ema_slow
        
        # Detect trend
        trend, trend_score = self._detect_trend(
            current_price, current_ema_fast, current_ema_slow, current_adx
        )
        
        # Detect volatility
        volatility, volatility_score = self._detect_volatility(current_atr_pct)
        
        # Trend strength (normalized ADX)
        trend_strength = min(current_adx / 100, 1.0) if not pd.isna(current_adx) else 0.0
        
        return RegimeSnapshot(
            trend=trend,
            volatility=volatility,
            trend_score=trend_score,
            volatility_score=volatility_score,
            trend_strength=trend_strength,
            ema_ratio=float(ema_ratio) if not pd.isna(ema_ratio) else None,
            adx=float(current_adx) if not pd.isna(current_adx) else None,
            atr_percentile=float(current_atr_pct) if not pd.isna(current_atr_pct) else None,
            price_above_ema200=price_above_ema_slow,
        )
    
    def _detect_trend(
        self,
        price: float,
        ema_fast: float,
        ema_slow: float,
        adx: float,
    ) -> tuple[RegimeTrend, float]:
        """
        Detect trend.
        
        Returns:
            (RegimeTrend, score from -1 to 1)
        """
        # Check for NaN
        if pd.isna(ema_fast) or pd.isna(ema_slow) or pd.isna(adx):
            return RegimeTrend.RANGE, 0.0
        
        # Trend strength
        is_trending = adx > self.config.adx_trend_threshold
        
        # Direction
        ema_ratio = ema_fast / ema_slow if ema_slow != 0 else 1.0
        price_above_ema_slow = price > ema_slow
        
        if is_trending:
            if ema_ratio > 1.0 and price_above_ema_slow:
                # Trend Up
                score = min((ema_ratio - 1) * 10, 1.0)  # Normalize
                return RegimeTrend.UP, score
            elif ema_ratio < 1.0 and not price_above_ema_slow:
                # Trend Down
                score = max((ema_ratio - 1) * 10, -1.0)
                return RegimeTrend.DOWN, score
        
        # Range
        return RegimeTrend.RANGE, 0.0
    
    def _detect_volatility(
        self,
        atr_percentile: float,
    ) -> tuple[RegimeVolatility, float]:
        """
        Detect volatility.
        
        Returns:
            (RegimeVolatility, score from 0 to 1)
        """
        if pd.isna(atr_percentile):
            return RegimeVolatility.NORMAL, 0.5
        
        score = atr_percentile / 100  # Normalize to 0-1
        
        if atr_percentile > self.config.atr_high_vol_percentile:
            return RegimeVolatility.HIGH, score
        elif atr_percentile < self.config.atr_low_vol_percentile:
            return RegimeVolatility.LOW, score
        else:
            return RegimeVolatility.NORMAL, score


# Backwards-compatible class alias
RegimeDetector = EmaAdxAtrRegimeDetector


def detect_regime(
    df: pd.DataFrame,
    config: RegimeDetectionConfig | None = None,
) -> Regime:
    """
    Convenience function for regime detection.
    
    Returns legacy Regime class for backwards compatibility.
    For new code, use EmaAdxAtrRegimeDetector directly with RegimeSnapshot.
    
    Args:
        df: DataFrame with OHLCV data
        config: Optional configuration (uses settings by default)
        
    Returns:
        Regime (legacy class)
    """
    detector = EmaAdxAtrRegimeDetector(config)
    snapshot = detector.detect(df)
    
    # Convert to legacy Regime for backwards compatibility
    return Regime(
        trend=snapshot.trend,
        volatility=snapshot.volatility,
        trend_score=snapshot.trend_score,
        volatility_score=snapshot.volatility_score,
        trend_strength=snapshot.trend_strength,
    )


def detect_regime_snapshot(
    df: pd.DataFrame,
    config: RegimeDetectionConfig | None = None,
) -> RegimeSnapshot:
    """
    Convenience function for regime detection with new contract.
    
    Args:
        df: DataFrame with OHLCV data
        config: Optional configuration (uses settings by default)
        
    Returns:
        RegimeSnapshot
    """
    detector = EmaAdxAtrRegimeDetector(config)
    return detector.detect(df)
