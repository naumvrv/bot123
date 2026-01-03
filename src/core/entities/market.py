"""
Market domain entities.

Represents market state and regime information.
Note: Decision logic (is_favorable_for_trend, is_high_risk, etc.) belongs in
strategy/signals layer, NOT in domain entities.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, UTC
from enum import Enum
from typing import Any


class TrendType(str, Enum):
    """Market trend type."""
    
    BULLISH = "bullish"
    BEARISH = "bearish"
    NEUTRAL = "neutral"
    RANGING = "ranging"
    
    def __str__(self) -> str:
        return self.value


class VolatilityLevel(str, Enum):
    """Volatility level classification."""
    
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    EXTREME = "extreme"
    
    def __str__(self) -> str:
        return self.value


@dataclass
class Regime:
    """
    Market regime classification.
    
    Combines trend and volatility information.
    This is a FACT/DATA container - decision logic belongs in strategy/signals layer.
    """
    
    trend: str = "neutral"
    volatility: str = "medium"
    strength: float = 0.5
    
    def __post_init__(self) -> None:
        """Normalize values."""
        self.trend = self.trend.lower()
        self.volatility = self.volatility.lower()
        self.strength = max(0.0, min(1.0, self.strength))
    
    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "trend": self.trend,
            "volatility": self.volatility,
            "strength": self.strength,
        }
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Regime":
        """Create from dictionary."""
        return cls(
            trend=data.get("trend", "neutral"),
            volatility=data.get("volatility", "medium"),
            strength=data.get("strength", 0.5),
        )


@dataclass
class OHLCV:
    """Single OHLCV candle."""
    
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    
    @property
    def is_bullish(self) -> bool:
        """Check if candle is bullish (close > open)."""
        return self.close > self.open
    
    @property
    def body_size(self) -> float:
        """Get candle body size."""
        return abs(self.close - self.open)
    
    @property
    def range_size(self) -> float:
        """Get full candle range."""
        return self.high - self.low


@dataclass
class MarketState:
    """
    Current market state for a symbol.
    
    Contains all relevant information for decision making.
    """
    
    symbol: str
    exchange: str
    market_type: str
    
    # Current price
    last_price: float
    bid: float | None = None
    ask: float | None = None
    
    # 24h stats
    price_change_24h: float = 0.0
    volume_24h: float = 0.0
    high_24h: float | None = None
    low_24h: float | None = None
    
    # Regime
    regime: Regime = field(default_factory=Regime)
    
    # Metadata
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
    timeframe: str = "1h"
    
    # Technical indicators (optional)
    indicators: dict[str, float] = field(default_factory=dict)
    
    @property
    def spread_percent(self) -> float | None:
        """Calculate bid-ask spread percentage."""
        if self.bid and self.ask and self.ask > 0:
            return (self.ask - self.bid) / self.ask * 100
        return None
    
    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "symbol": self.symbol,
            "exchange": self.exchange,
            "market_type": self.market_type,
            "last_price": self.last_price,
            "bid": self.bid,
            "ask": self.ask,
            "price_change_24h": self.price_change_24h,
            "volume_24h": self.volume_24h,
            "high_24h": self.high_24h,
            "low_24h": self.low_24h,
            "regime": self.regime.to_dict(),
            "timestamp": self.timestamp.isoformat(),
            "timeframe": self.timeframe,
            "indicators": self.indicators,
        }

