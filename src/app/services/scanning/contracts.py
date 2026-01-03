"""
Scanning contracts - data classes for scan pipeline.

These contracts define the interface between orchestration and execution layers,
ensuring no raw dicts/strings are passed between modules (ERROR-24).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, UTC
from enum import Enum
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from src.signals.generator import SignalCandidate
    from src.signals.validator.signal_validator import ValidationResult


class ScanResultReason(str, Enum):
    """Reason for scan result (why signal was/wasn't generated)."""
    
    SUCCESS = "success"
    INSUFFICIENT_DATA = "insufficient_data"
    NO_FEATURES = "no_features"
    NO_CANDIDATE = "no_candidate"  # ML returned HOLD/NO_TRADE
    VALIDATION_FAILED = "validation_failed"
    TIMEOUT = "timeout"
    ERROR = "error"


class ScanStatus(str, Enum):
    """Overall scan status."""
    
    COMPLETED = "completed"
    DEGRADED = "degraded"  # Completed with high error rate
    FAILED = "failed"


@dataclass
class ScanRequest:
    """
    Request parameters for market scanning.
    
    Separates "what to scan" from "how to scan" - all parameters
    needed for a scan are bundled here.
    """
    
    # Market selection
    exchange: str
    market_type: str
    symbols: list[str]
    timeframes: list[str]
    
    # Validation thresholds
    confidence_threshold: float
    min_rr: float
    regime_filter_enabled: bool = True
    
    # Optional metadata
    user_id: int | None = None
    request_id: str | None = None
    
    def __post_init__(self) -> None:
        """Validate request parameters."""
        if not self.symbols:
            raise ValueError("symbols list cannot be empty")
        if not self.timeframes:
            raise ValueError("timeframes list cannot be empty")
        if not 0 <= self.confidence_threshold <= 1:
            raise ValueError("confidence_threshold must be between 0 and 1")
        if self.min_rr < 0:
            raise ValueError("min_rr must be non-negative")


@dataclass
class ScanSymbolResult:
    """
    Result of scanning a single symbol on a single timeframe.
    
    Contains either a signal candidate or information about why
    no signal was generated.
    """
    
    symbol: str
    timeframe: str
    reason: ScanResultReason
    
    # Signal data (present if reason == SUCCESS or VALIDATION_FAILED)
    candidate: "SignalCandidate | None" = None
    validation: "ValidationResult | None" = None
    
    # Error info (present if reason == ERROR or TIMEOUT)
    error_message: str | None = None
    
    # Timing
    latency_ms: float = 0.0
    
    @property
    def is_success(self) -> bool:
        """Check if scan produced a valid signal."""
        return self.reason == ScanResultReason.SUCCESS
    
    @property
    def is_error(self) -> bool:
        """Check if scan failed with an error."""
        return self.reason in (ScanResultReason.ERROR, ScanResultReason.TIMEOUT)


@dataclass
class ScanExecutionStats:
    """
    Execution statistics for a scan operation.
    
    Tracks timing, error rates, and retry counts for monitoring
    and degradation detection.
    """
    
    # Counts
    total_tasks: int = 0
    completed: int = 0
    success: int = 0
    validation_failed: int = 0
    no_candidate: int = 0
    insufficient_data: int = 0
    no_features: int = 0
    timeouts: int = 0
    errors: int = 0
    retries: int = 0
    
    # Timing
    start_time: datetime = field(default_factory=lambda: datetime.now(UTC))
    end_time: datetime | None = None
    total_latency_ms: float = 0.0
    
    @property
    def duration_seconds(self) -> float:
        """Get total scan duration in seconds."""
        if self.end_time is None:
            return (datetime.now(UTC) - self.start_time).total_seconds()
        return (self.end_time - self.start_time).total_seconds()
    
    @property
    def error_rate(self) -> float:
        """Get error rate (errors + timeouts / completed)."""
        if self.completed == 0:
            return 0.0
        return (self.errors + self.timeouts) / self.completed
    
    @property
    def avg_latency_ms(self) -> float:
        """Get average latency per task."""
        if self.completed == 0:
            return 0.0
        return self.total_latency_ms / self.completed
    
    def update_from_result(self, result: ScanSymbolResult) -> None:
        """Update stats from a single result."""
        self.completed += 1
        self.total_latency_ms += result.latency_ms
        
        if result.reason == ScanResultReason.SUCCESS:
            self.success += 1
        elif result.reason == ScanResultReason.VALIDATION_FAILED:
            self.validation_failed += 1
        elif result.reason == ScanResultReason.NO_CANDIDATE:
            self.no_candidate += 1
        elif result.reason == ScanResultReason.INSUFFICIENT_DATA:
            self.insufficient_data += 1
        elif result.reason == ScanResultReason.NO_FEATURES:
            self.no_features += 1
        elif result.reason == ScanResultReason.TIMEOUT:
            self.timeouts += 1
        elif result.reason == ScanResultReason.ERROR:
            self.errors += 1
    
    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for logging/debugging."""
        return {
            "total_tasks": self.total_tasks,
            "completed": self.completed,
            "success": self.success,
            "validation_failed": self.validation_failed,
            "no_candidate": self.no_candidate,
            "insufficient_data": self.insufficient_data,
            "no_features": self.no_features,
            "timeouts": self.timeouts,
            "errors": self.errors,
            "retries": self.retries,
            "duration_s": round(self.duration_seconds, 2),
            "error_rate": round(self.error_rate, 3),
            "avg_latency_ms": round(self.avg_latency_ms, 1),
        }


@dataclass
class ScanSummaryV2:
    """
    Complete scan summary with signals and statistics.
    
    Extended version of ScanSummary with execution stats
    and status tracking.
    """
    
    # Results
    results: list[ScanSymbolResult] = field(default_factory=list)
    
    # Execution stats
    stats: ScanExecutionStats = field(default_factory=ScanExecutionStats)
    
    # Status
    status: ScanStatus = ScanStatus.COMPLETED
    
    # Request context
    request: ScanRequest | None = None
    
    @property
    def signals(self) -> list["SignalCandidate"]:
        """Get all successful signals."""
        return [
            r.candidate
            for r in self.results
            if r.candidate is not None and r.reason == ScanResultReason.SUCCESS
        ]
    
    @property
    def signals_count(self) -> int:
        """Get count of successful signals."""
        return len(self.signals)
    
    def determine_status(self, degraded_threshold: float = 0.3) -> ScanStatus:
        """
        Determine scan status based on error rate.
        
        Args:
            degraded_threshold: Error rate threshold for DEGRADED status
            
        Returns:
            ScanStatus
        """
        if self.stats.completed == 0:
            return ScanStatus.FAILED
        
        if self.stats.error_rate >= degraded_threshold:
            return ScanStatus.DEGRADED
        
        return ScanStatus.COMPLETED

