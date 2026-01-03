"""
Confidence value object.

Represents ML model confidence with validation.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Confidence:
    """
    Confidence value object.
    
    Represents a confidence value between 0 and 1.
    Immutable and validated.
    """
    
    value: float
    
    def __post_init__(self) -> None:
        """Validate confidence value."""
        if not 0.0 <= self.value <= 1.0:
            raise ValueError(f"Confidence must be between 0 and 1, got {self.value}")
    
    @classmethod
    def from_percent(cls, percent: float) -> "Confidence":
        """Create from percentage (0-100)."""
        return cls(percent / 100.0)
    
    @property
    def percent(self) -> float:
        """Get as percentage (0-100)."""
        return self.value * 100
    
    def above_threshold(self, threshold: float) -> bool:
        """Check if confidence is above threshold."""
        return self.value >= threshold
    
    def __str__(self) -> str:
        return f"{self.percent:.1f}%"
    
    def __float__(self) -> float:
        return self.value
    
    def __lt__(self, other: "Confidence | float") -> bool:
        other_val = other.value if isinstance(other, Confidence) else other
        return self.value < other_val
    
    def __le__(self, other: "Confidence | float") -> bool:
        other_val = other.value if isinstance(other, Confidence) else other
        return self.value <= other_val
    
    def __gt__(self, other: "Confidence | float") -> bool:
        other_val = other.value if isinstance(other, Confidence) else other
        return self.value > other_val
    
    def __ge__(self, other: "Confidence | float") -> bool:
        other_val = other.value if isinstance(other, Confidence) else other
        return self.value >= other_val


# Common confidence thresholds
MIN_CONFIDENCE = Confidence(0.5)
HIGH_CONFIDENCE = Confidence(0.7)
VERY_HIGH_CONFIDENCE = Confidence(0.85)

