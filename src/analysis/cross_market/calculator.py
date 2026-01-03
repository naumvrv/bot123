"""
Cross-market calculations - pure functions only.

No IO operations here - data fetching is done by services.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.analysis.contracts import CrossMarketSnapshot
from src.config import get_logger

logger = get_logger(__name__)


class CrossMarketCalculator:
    """
    Pure calculator for cross-market features.
    
    Takes returns/volumes as inputs, computes features.
    No IO operations - all data must be provided.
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
            btc_volumes: BTC volumes (optional, for dominance)
            eth_volumes: ETH volumes (optional, for dominance)
            
        Returns:
            CrossMarketSnapshot with computed features
        """
        # Validate minimum data
        if len(symbol_returns) < 24 or len(btc_returns) < 24:
            return CrossMarketSnapshot.neutral()
        
        try:
            # Compute correlations
            corr_btc_24h = self._rolling_correlation(symbol_returns, btc_returns, 24)
            corr_btc_7d = self._rolling_correlation(
                symbol_returns, btc_returns, 
                min(168, len(symbol_returns), len(btc_returns))
            )
            
            # Relative strength
            rs_btc = self._relative_strength(symbol_returns, btc_returns)
            rs_eth = self._relative_strength(symbol_returns, eth_returns) if len(eth_returns) >= 24 else 0.0
            
            # Market trend (24h BTC return, normalized)
            market_trend = btc_returns.tail(24).sum()
            market_trend = float(np.clip(market_trend * 10, -1, 1))
            
            # BTC dominance from volumes
            btc_dominance = 0.5
            if btc_volumes is not None and eth_volumes is not None:
                btc_vol = btc_volumes.tail(24).sum()
                eth_vol = eth_volumes.tail(24).sum()
                if btc_vol + eth_vol > 0:
                    btc_dominance = btc_vol / (btc_vol + eth_vol)
            
            # Risk on/off (by BTC trend)
            risk_on = float(np.sign(btc_returns.tail(24).mean()))
            
            return CrossMarketSnapshot(
                correlation_btc_24h=corr_btc_24h,
                correlation_btc_7d=corr_btc_7d,
                btc_dominance=btc_dominance,
                btc_dominance_change=0.0,  # Would need historical data
                market_risk_on=risk_on,
                relative_strength_btc=rs_btc,
                relative_strength_eth=rs_eth,
                crypto_market_trend=market_trend,
            )
            
        except Exception as e:
            logger.warning(f"Error computing cross-market features: {e}")
            return CrossMarketSnapshot.neutral()
    
    def _rolling_correlation(
        self,
        series1: pd.Series,
        series2: pd.Series,
        window: int,
    ) -> float:
        """Compute rolling correlation."""
        if len(series1) < window or len(series2) < window:
            return 0.0
        
        # Align lengths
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
        Compute relative strength.
        
        RS > 0: symbol stronger than benchmark
        RS < 0: symbol weaker than benchmark
        """
        if len(symbol_returns) < 24 or len(benchmark_returns) < 24:
            return 0.0
        
        symbol_perf = symbol_returns.tail(24).sum()
        benchmark_perf = benchmark_returns.tail(24).sum()
        
        rs = symbol_perf - benchmark_perf
        
        # Normalize
        return float(np.clip(rs * 10, -1, 1))


def candles_to_returns(candles: list) -> pd.Series:
    """
    Convert candle list to returns series.
    
    Utility function for converting OHLCV data to returns.
    
    Args:
        candles: List of candle objects with .close attribute
        
    Returns:
        pd.Series of returns
    """
    if not candles:
        return pd.Series(dtype=float)
    
    closes = pd.Series([float(c.close) for c in candles])
    returns = closes.pct_change().dropna()
    return returns


def candles_to_volumes(candles: list) -> pd.Series:
    """
    Extract volumes from candle list.
    
    Args:
        candles: List of candle objects with .volume attribute
        
    Returns:
        pd.Series of volumes
    """
    if not candles:
        return pd.Series(dtype=float)
    
    return pd.Series([float(c.volume) for c in candles])

