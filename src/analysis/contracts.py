"""
Analysis contracts module.

Defines unified data structures (contracts) for analysis outputs.
All analyzers should return these dataclass types to ensure consistency.

Key principles:
- These are FACTS/DATA containers, NOT decision makers
- No methods like is_tradeable(), should_trade(), etc.
- Decision logic belongs in strategy/signals layer
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, UTC
from typing import Any, Protocol

import pandas as pd

from src.config.constants import RegimeTrend, RegimeVolatility


@dataclass(frozen=True)
class RegimeSnapshot:
    """
    Market regime snapshot - FACTS only.
    
    Contains classification and scores for market regime.
    Decision logic (is_tradeable, etc.) belongs in strategy/signals layer.
    """
    
    # Classification
    trend: RegimeTrend
    volatility: RegimeVolatility
    
    # Numeric scores for ML features
    trend_score: float  # -1 to 1 (down to up)
    volatility_score: float  # 0 to 1 (low to high)
    trend_strength: float  # 0 to 1 (ADX normalized)
    
    # Raw facts (optional, for debugging/analysis)
    ema_ratio: float | None = None  # EMA50/EMA200
    adx: float | None = None
    atr_percentile: float | None = None
    price_above_ema200: bool | None = None
    
    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "trend": self.trend.value,
            "volatility": self.volatility.value,
            "trend_score": self.trend_score,
            "volatility_score": self.volatility_score,
            "trend_strength": self.trend_strength,
            "ema_ratio": self.ema_ratio,
            "adx": self.adx,
            "atr_percentile": self.atr_percentile,
            "price_above_ema200": self.price_above_ema200,
        }
    
    def to_ml_context(self) -> tuple[int, int]:
        """
        Convert to ML context integers.
        
        Returns:
            (regime_trend, regime_volatility) as integers:
            - trend: 1=UP, -1=DOWN, 0=RANGE
            - volatility: 1=HIGH, -1=LOW, 0=NORMAL
        """
        trend_map = {
            RegimeTrend.UP: 1,
            RegimeTrend.DOWN: -1,
            RegimeTrend.RANGE: 0,
        }
        vol_map = {
            RegimeVolatility.HIGH: 1,
            RegimeVolatility.LOW: -1,
            RegimeVolatility.NORMAL: 0,
        }
        return trend_map.get(self.trend, 0), vol_map.get(self.volatility, 0)


@dataclass(frozen=True)
class CrossMarketSnapshot:
    """
    Cross-market analysis snapshot - FACTS only.
    
    Contains correlations and relative strength metrics.
    """
    
    # Correlations with BTC
    correlation_btc_24h: float  # correlation over 24h
    correlation_btc_7d: float  # correlation over 7 days
    
    # BTC dominance
    btc_dominance: float  # 0-1
    btc_dominance_change: float  # change over period
    
    # Risk on/off indicator
    market_risk_on: float  # -1 (risk off) to 1 (risk on)
    
    # Relative strength
    relative_strength_btc: float  # strength vs BTC
    relative_strength_eth: float  # strength vs ETH
    
    # Market trend indicator
    crypto_market_trend: float  # -1 to 1
    
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
    
    def to_dict(self) -> dict[str, float]:
        """Convert to dictionary for features."""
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
    
    @classmethod
    def neutral(cls) -> "CrossMarketSnapshot":
        """Create neutral snapshot (for error cases)."""
        return cls(
            correlation_btc_24h=0.5,
            correlation_btc_7d=0.5,
            btc_dominance=0.5,
            btc_dominance_change=0.0,
            market_risk_on=0.0,
            relative_strength_btc=0.0,
            relative_strength_eth=0.0,
            crypto_market_trend=0.0,
        )


class RegimeDetectorProtocol(Protocol):
    """
    Protocol for regime detectors.
    
    Allows swapping implementations without changing consumers.
    """
    
    def detect(self, df: pd.DataFrame) -> RegimeSnapshot:
        """
        Detect market regime from OHLCV data.
        
        Args:
            df: DataFrame with columns: open, high, low, close, volume
            
        Returns:
            RegimeSnapshot with regime classification and scores
        """
        ...


class CrossMarketCalculatorProtocol(Protocol):
    """
    Protocol for cross-market calculators.
    
    Note: This is for pure calculations only.
    IO (fetching data) should be done in a separate service.
    """
    
    def compute(
        self,
        symbol_returns: pd.Series,
        btc_returns: pd.Series,
        eth_returns: pd.Series,
        btc_volumes: pd.Series | None = None,
        eth_volumes: pd.Series | None = None,
    ) -> CrossMarketSnapshot:
        """
        Compute cross-market features from returns data.
        
        Args:
            symbol_returns: Returns for the target symbol
            btc_returns: Returns for BTC
            eth_returns: Returns for ETH
            btc_volumes: BTC volumes (optional)
            eth_volumes: ETH volumes (optional)
            
        Returns:
            CrossMarketSnapshot with computed features
        """
        ...


# Utility functions for regime context conversion

def regime_to_ml_context(regime: RegimeSnapshot) -> tuple[int, int]:
    """
    Convert RegimeSnapshot to ML context integers.
    
    This is the single source of truth for regime -> int mapping.
    
    Args:
        regime: RegimeSnapshot
        
    Returns:
        (regime_trend, regime_volatility) as integers
    """
    return regime.to_ml_context()


def ml_context_to_regime_enums(
    trend_int: int,
    vol_int: int,
) -> tuple[RegimeTrend, RegimeVolatility]:
    """
    Convert ML context integers back to regime enums.
    
    Args:
        trend_int: -1, 0, or 1
        vol_int: -1, 0, or 1
        
    Returns:
        (RegimeTrend, RegimeVolatility)
    """
    trend_map = {
        1: RegimeTrend.UP,
        -1: RegimeTrend.DOWN,
        0: RegimeTrend.RANGE,
    }
    vol_map = {
        1: RegimeVolatility.HIGH,
        -1: RegimeVolatility.LOW,
        0: RegimeVolatility.NORMAL,
    }
    return trend_map.get(trend_int, RegimeTrend.RANGE), vol_map.get(vol_int, RegimeVolatility.NORMAL)

