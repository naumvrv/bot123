"""
Price value objects.

Represents price and price ranges with validation.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Price:
    """
    Price value object.
    
    Represents a non-negative price value.
    Immutable and validated.
    """
    
    value: float
    
    def __post_init__(self) -> None:
        """Validate price value."""
        if self.value < 0:
            raise ValueError(f"Price cannot be negative, got {self.value}")
    
    def percent_diff(self, other: "Price") -> float:
        """Calculate percentage difference from other price."""
        if self.value == 0:
            return 0.0
        return ((other.value - self.value) / self.value) * 100
    
    def __str__(self) -> str:
        return f"{self.value:.8g}"
    
    def __float__(self) -> float:
        return self.value
    
    def __add__(self, other: "Price | float") -> "Price":
        other_val = other.value if isinstance(other, Price) else other
        return Price(self.value + other_val)
    
    def __sub__(self, other: "Price | float") -> "Price":
        other_val = other.value if isinstance(other, Price) else other
        return Price(max(0, self.value - other_val))
    
    def __mul__(self, factor: float) -> "Price":
        return Price(self.value * factor)
    
    def __lt__(self, other: "Price | float") -> bool:
        other_val = other.value if isinstance(other, Price) else other
        return self.value < other_val
    
    def __le__(self, other: "Price | float") -> bool:
        other_val = other.value if isinstance(other, Price) else other
        return self.value <= other_val
    
    def __gt__(self, other: "Price | float") -> bool:
        other_val = other.value if isinstance(other, Price) else other
        return self.value > other_val
    
    def __ge__(self, other: "Price | float") -> bool:
        other_val = other.value if isinstance(other, Price) else other
        return self.value >= other_val


@dataclass(frozen=True)
class PriceRange:
    """
    Price range value object.
    
    Represents a range between two prices (low to high).
    """
    
    low: Price
    high: Price
    
    def __post_init__(self) -> None:
        """Validate range."""
        if self.low > self.high:
            raise ValueError(
                f"Low price ({self.low}) cannot be greater than high ({self.high})"
            )
    
    @classmethod
    def from_values(cls, low: float, high: float) -> "PriceRange":
        """Create from float values."""
        return cls(Price(low), Price(high))
    
    @property
    def spread(self) -> float:
        """Get absolute spread."""
        return self.high.value - self.low.value
    
    @property
    def spread_percent(self) -> float:
        """Get spread as percentage of low price."""
        if self.low.value == 0:
            return 0.0
        return (self.spread / self.low.value) * 100
    
    @property
    def midpoint(self) -> Price:
        """Get midpoint of range."""
        return Price((self.low.value + self.high.value) / 2)
    
    def contains(self, price: Price | float) -> bool:
        """Check if price is within range (inclusive)."""
        val = price.value if isinstance(price, Price) else price
        return self.low.value <= val <= self.high.value
    
    def __str__(self) -> str:
        return f"{self.low} - {self.high}"

