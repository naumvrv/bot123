"""
Cross-market correlations module.

DEPRECATED: This module provides backwards compatibility.
New code should use:
- src.analysis.cross_market.calculator for pure calculations
- src.data.services.cross_market_service for IO + calculations
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import numpy as np
import pandas as pd

from src.analysis.contracts import CrossMarketSnapshot
from src.analysis.cross_market.calculator import (
    CrossMarketCalculator,
    candles_to_returns,
    candles_to_volumes,
)
from src.config import Exchange, MarketType, get_logger

logger = get_logger(__name__)


@dataclass
class CrossMarketFeatures:
    """
    Cross-market features (legacy class).
    
    DEPRECATED: Use CrossMarketSnapshot from src.analysis.contracts for new code.
    """
    
    # Correlations with BTC
    correlation_btc_24h: float  # 24h correlation
    correlation_btc_7d: float  # 7 day correlation
    
    # BTC dominance
    btc_dominance: float  # 0-1
    btc_dominance_change: float  # change over period
    
    # Traditional market correlation (simplified)
    market_risk_on: float  # -1 (risk off) to 1 (risk on)
    
    # Relative strength
    relative_strength_btc: float  # strength vs BTC
    relative_strength_eth: float  # strength vs ETH
    
    # Market regime indicators
    crypto_market_trend: float  # -1 to 1
    
    timestamp: datetime = field(default_factory=datetime.utcnow)
    
    def to_dict(self) -> dict[str, float]:
        """Convert to dictionary."""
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
        """Convert to numpy array."""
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
    
    def to_snapshot(self) -> CrossMarketSnapshot:
        """Convert to new CrossMarketSnapshot."""
        return CrossMarketSnapshot(
            correlation_btc_24h=self.correlation_btc_24h,
            correlation_btc_7d=self.correlation_btc_7d,
            btc_dominance=self.btc_dominance,
            btc_dominance_change=self.btc_dominance_change,
            market_risk_on=self.market_risk_on,
            relative_strength_btc=self.relative_strength_btc,
            relative_strength_eth=self.relative_strength_eth,
            crypto_market_trend=self.crypto_market_trend,
        )
    
    @classmethod
    def from_snapshot(cls, snapshot: CrossMarketSnapshot) -> "CrossMarketFeatures":
        """Create from new CrossMarketSnapshot."""
        return cls(
            correlation_btc_24h=snapshot.correlation_btc_24h,
            correlation_btc_7d=snapshot.correlation_btc_7d,
            btc_dominance=snapshot.btc_dominance,
            btc_dominance_change=snapshot.btc_dominance_change,
            market_risk_on=snapshot.market_risk_on,
            relative_strength_btc=snapshot.relative_strength_btc,
            relative_strength_eth=snapshot.relative_strength_eth,
            crypto_market_trend=snapshot.crypto_market_trend,
        )


class CrossMarketAnalyzer:
    """
    Cross-market analyzer (legacy class with IO).
    
    DEPRECATED: Use CrossMarketService from src.data.services for new code.
    This class is kept for backwards compatibility.
    """
    
    def __init__(
        self,
        exchange: Exchange = Exchange.BINANCE,
        market_type: MarketType = MarketType.SPOT,
    ) -> None:
        self.exchange = exchange
        self.market_type = market_type
        self.calculator = CrossMarketCalculator()
    
    async def calculate_features(
        self,
        symbol: str,
        lookback_hours: int = 168,
    ) -> CrossMarketFeatures:
        """
        Calculate cross-market features.
        
        DEPRECATED: Use CrossMarketService.get_features() for new code.
        """
        # Import here to avoid circular imports
        from src.data.collectors import get_collector
        
        try:
            collector = get_collector(self.exchange)
            
            # Fetch data
            symbol_candles = await collector.fetch_ohlcv(
                symbol=symbol,
                timeframe="1h",
                market_type=self.market_type,
                limit=lookback_hours,
            )
            
            if len(symbol_candles) < 24:
                return self._create_neutral_features()
            
            btc_candles = await collector.fetch_ohlcv(
                symbol="BTC/USDT",
                timeframe="1h",
                market_type=self.market_type,
                limit=lookback_hours,
            )
            
            eth_candles = await collector.fetch_ohlcv(
                symbol="ETH/USDT",
                timeframe="1h",
                market_type=self.market_type,
                limit=lookback_hours,
            )
            
            # Convert to returns/volumes
            symbol_returns = candles_to_returns(symbol_candles)
            btc_returns = candles_to_returns(btc_candles)
            eth_returns = candles_to_returns(eth_candles)
            btc_volumes = candles_to_volumes(btc_candles)
            eth_volumes = candles_to_volumes(eth_candles)
            
            # Compute using pure calculator
            snapshot = self.calculator.compute(
                symbol_returns=symbol_returns,
                btc_returns=btc_returns,
                eth_returns=eth_returns,
                btc_volumes=btc_volumes,
                eth_volumes=eth_volumes,
            )
            
            # Convert to legacy format
            return CrossMarketFeatures.from_snapshot(snapshot)
            
        except Exception as e:
            logger.warning(f"Error calculating cross-market features: {e}")
            return self._create_neutral_features()
    
    def _create_neutral_features(self) -> CrossMarketFeatures:
        """Create neutral features."""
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
    Convenience function for calculating cross-market features.
    
    DEPRECATED: Use get_cross_market_features from src.data.services for new code.
    """
    analyzer = CrossMarketAnalyzer(exchange, market_type)
    return await analyzer.calculate_features(symbol, lookback_hours)
