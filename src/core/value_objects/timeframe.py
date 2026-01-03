"""
Timeframe value object.

Represents trading timeframes with validation and utilities.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class TimeframeUnit(str, Enum):
    """Timeframe unit."""
    
    MINUTE = "m"
    HOUR = "h"
    DAY = "d"
    WEEK = "w"
    MONTH = "M"


# Valid timeframes
VALID_TIMEFRAMES = frozenset({
    "1m", "3m", "5m", "15m", "30m",
    "1h", "2h", "4h", "6h", "8h", "12h",
    "1d", "3d",
    "1w",
    "1M",
})


@dataclass(frozen=True)
class Timeframe:
    """
    Timeframe value object.
    
    Represents a trading timeframe like '1h', '4h', '1d'.
    Immutable and validated.
    """
    
    value: str
    
    def __post_init__(self) -> None:
        """Validate timeframe value."""
        if self.value not in VALID_TIMEFRAMES:
            raise ValueError(
                f"Invalid timeframe '{self.value}'. "
                f"Valid: {sorted(VALID_TIMEFRAMES)}"
            )
    
    @property
    def minutes(self) -> int:
        """Get timeframe duration in minutes."""
        multipliers = {
            "m": 1,
            "h": 60,
            "d": 1440,
            "w": 10080,
            "M": 43200,
        }
        
        # Parse value like "1h", "4h", "1d"
        unit = self.value[-1]
        number = int(self.value[:-1])
        
        return number * multipliers.get(unit, 0)
    
    @property
    def unit(self) -> str:
        """Get timeframe unit (m, h, d, w, M)."""
        return self.value[-1]
    
    @property
    def number(self) -> int:
        """Get numeric part of timeframe."""
        return int(self.value[:-1])
    
    @property
    def is_intraday(self) -> bool:
        """Check if timeframe is intraday (< 1 day)."""
        return self.minutes < 1440
    
    @property
    def is_daily_or_higher(self) -> bool:
        """Check if timeframe is daily or higher."""
        return self.minutes >= 1440
    
    def __str__(self) -> str:
        return self.value
    
    def __lt__(self, other: "Timeframe") -> bool:
        return self.minutes < other.minutes
    
    def __le__(self, other: "Timeframe") -> bool:
        return self.minutes <= other.minutes


# Common timeframe instances
TF_1M = Timeframe("1m")
TF_5M = Timeframe("5m")
TF_15M = Timeframe("15m")
TF_1H = Timeframe("1h")
TF_4H = Timeframe("4h")
TF_1D = Timeframe("1d")

