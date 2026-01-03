"""
Signal domain entity.

Represents a trading signal with all its properties.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, UTC
from enum import Enum
from typing import Any


class SignalDirection(str, Enum):
    """Direction of the signal."""
    
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"
    
    def __str__(self) -> str:
        return self.value


class SignalOutcome(str, Enum):
    """Outcome of the signal after evaluation period."""
    
    TP = "TP"           # Take profit hit
    SL = "SL"           # Stop loss hit
    EXPIRED = "EXPIRED"  # Neither TP nor SL hit within horizon
    PENDING = "PENDING"  # Not yet evaluated
    CANCELLED = "CANCELLED"  # Signal was cancelled
    
    def __str__(self) -> str:
        return self.value
    
    @property
    def is_success(self) -> bool:
        """Check if outcome is successful."""
        return self == SignalOutcome.TP


@dataclass
class Signal:
    """
    Trading signal domain entity.
    
    Represents a complete signal with:
    - Symbol and timing info
    - Entry/exit levels
    - Confidence and risk metrics
    - Lifecycle tracking
    """
    
    # Identification
    id: int | None = None
    
    # Market info
    symbol: str = ""
    timeframe: str = "1h"
    exchange: str = "binance"
    market_type: str = "spot"
    
    # Direction and confidence
    direction: SignalDirection = SignalDirection.HOLD
    confidence: float = 0.0
    
    # Price levels
    entry_price: float = 0.0
    entry_zone_low: float | None = None
    entry_zone_high: float | None = None
    stop_loss: float = 0.0
    tp1: float = 0.0
    tp2: float | None = None
    tp3: float | None = None
    
    # Risk metrics
    risk_reward: float = 0.0
    risk_percent: float | None = None
    
    # Timing
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    expires_at: datetime | None = None
    
    # Outcome tracking
    outcome: SignalOutcome = SignalOutcome.PENDING
    outcome_at: datetime | None = None
    actual_exit_price: float | None = None
    pnl_percent: float | None = None
    
    # Context
    regime_trend: str | None = None
    regime_volatility: str | None = None
    reason: str | None = None
    model_version: str | None = None
    features_snapshot: dict[str, Any] | None = None
    
    def __post_init__(self) -> None:
        """Validate signal after creation."""
        if isinstance(self.direction, str):
            self.direction = SignalDirection(self.direction)
        if isinstance(self.outcome, str):
            self.outcome = SignalOutcome(self.outcome)
    
    @property
    def is_actionable(self) -> bool:
        """Check if signal is actionable (BUY or SELL)."""
        return self.direction in (SignalDirection.BUY, SignalDirection.SELL)
    
    @property
    def is_pending(self) -> bool:
        """Check if signal outcome is still pending."""
        return self.outcome == SignalOutcome.PENDING
    
    @property
    def is_long(self) -> bool:
        """Check if signal is a long (buy) signal."""
        return self.direction == SignalDirection.BUY
    
    @property
    def is_short(self) -> bool:
        """Check if signal is a short (sell) signal."""
        return self.direction == SignalDirection.SELL
    
    def calculate_risk_percent(self) -> float:
        """Calculate risk percentage from entry to stop loss."""
        if self.entry_price <= 0 or self.stop_loss <= 0:
            return 0.0
        
        if self.is_long:
            return abs(self.entry_price - self.stop_loss) / self.entry_price * 100
        else:
            return abs(self.stop_loss - self.entry_price) / self.entry_price * 100
    
    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "id": self.id,
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "exchange": self.exchange,
            "market_type": self.market_type,
            "direction": str(self.direction),
            "confidence": self.confidence,
            "entry_price": self.entry_price,
            "entry_zone_low": self.entry_zone_low,
            "entry_zone_high": self.entry_zone_high,
            "stop_loss": self.stop_loss,
            "tp1": self.tp1,
            "tp2": self.tp2,
            "tp3": self.tp3,
            "risk_reward": self.risk_reward,
            "outcome": str(self.outcome),
            "regime_trend": self.regime_trend,
            "regime_volatility": self.regime_volatility,
            "reason": self.reason,
            "model_version": self.model_version,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Signal":
        """Create from dictionary."""
        # Convert string direction/outcome to enum
        if "direction" in data and isinstance(data["direction"], str):
            data["direction"] = SignalDirection(data["direction"])
        if "outcome" in data and isinstance(data["outcome"], str):
            data["outcome"] = SignalOutcome(data["outcome"])
        
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})

