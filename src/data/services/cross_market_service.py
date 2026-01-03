"""
Cross-market data service.

Handles IO (data fetching) and delegates calculations to pure calculator.
This is the proper location for IO operations, not in analysis layer.
"""
from __future__ import annotations

from src.analysis.contracts import CrossMarketSnapshot
from src.analysis.cross_market.calculator import (
    CrossMarketCalculator,
    candles_to_returns,
    candles_to_volumes,
)
from src.config import Exchange, MarketType, get_logger
from src.data.collectors import get_collector

logger = get_logger(__name__)


class CrossMarketService:
    """
    Service for cross-market feature calculation.
    
    Handles:
    - Data fetching from exchanges (IO)
    - Transformation to returns/volumes
    - Delegation to pure calculator
    """
    
    def __init__(
        self,
        exchange: Exchange = Exchange.BINANCE,
        market_type: MarketType = MarketType.SPOT,
    ) -> None:
        self.exchange = exchange
        self.market_type = market_type
        self.calculator = CrossMarketCalculator()
    
    async def get_features(
        self,
        symbol: str,
        lookback_hours: int = 168,  # 7 days
    ) -> CrossMarketSnapshot:
        """
        Get cross-market features for a symbol.
        
        Fetches data from exchange and computes features.
        
        Args:
            symbol: Trading pair (e.g., "SOL/USDT")
            lookback_hours: Lookback period in hours
            
        Returns:
            CrossMarketSnapshot with computed features
        """
        try:
            collector = get_collector(self.exchange)
            
            # Fetch symbol data
            symbol_candles = await collector.fetch_ohlcv(
                symbol=symbol,
                timeframe="1h",
                market_type=self.market_type,
                limit=lookback_hours,
            )
            
            if len(symbol_candles) < 24:
                return CrossMarketSnapshot.neutral()
            
            # Fetch BTC data
            btc_candles = await collector.fetch_ohlcv(
                symbol="BTC/USDT",
                timeframe="1h",
                market_type=self.market_type,
                limit=lookback_hours,
            )
            
            # Fetch ETH data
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
            
            # Delegate to pure calculator
            return self.calculator.compute(
                symbol_returns=symbol_returns,
                btc_returns=btc_returns,
                eth_returns=eth_returns,
                btc_volumes=btc_volumes,
                eth_volumes=eth_volumes,
            )
            
        except Exception as e:
            logger.warning(f"Error fetching cross-market data: {e}")
            return CrossMarketSnapshot.neutral()


async def get_cross_market_features(
    symbol: str,
    exchange: Exchange = Exchange.BINANCE,
    market_type: MarketType = MarketType.SPOT,
    lookback_hours: int = 168,
) -> CrossMarketSnapshot:
    """
    Convenience function for getting cross-market features.
    
    Args:
        symbol: Trading pair
        exchange: Exchange to use
        market_type: Market type
        lookback_hours: Lookback period
        
    Returns:
        CrossMarketSnapshot
    """
    service = CrossMarketService(exchange, market_type)
    return await service.get_features(symbol, lookback_hours)

