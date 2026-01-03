"""
Component interfaces (Protocols) for dependency injection.

These protocols define contracts for components, enabling:
- Loose coupling between modules
- Easy testing with mocks
- Flexible component replacement
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol

from src.app.state import HealthStatus


# =============================================================================
# Health Check Protocol
# =============================================================================

@dataclass
class ComponentHealth:
    """Health status of a component."""
    
    name: str
    status: HealthStatus
    latency_ms: float = 0.0
    details: dict[str, Any] = field(default_factory=dict)
    last_check: datetime | None = None
    error: str | None = None


class HealthCheckable(Protocol):
    """Protocol for components that can report health status."""
    
    async def health_check(self) -> ComponentHealth:
        """
        Perform health check and return status.
        
        Returns:
            ComponentHealth with current status
        """
        ...


# =============================================================================
# Scheduler Protocol
# =============================================================================

@dataclass
class ScanParams:
    """Parameters for market scanning."""
    
    exchange: str
    market_type: str
    mode: str
    timeframes: list[str]
    top_n: int
    confidence_threshold: float
    min_rr: float
    regime_filter_enabled: bool


@dataclass
class ScanResult:
    """Result of market scanning."""
    
    signals_count: int
    symbols_scanned: int
    duration_seconds: float
    errors: list[str] = field(default_factory=list)


class Scheduler(Protocol):
    """Protocol for task scheduler."""
    
    async def start(self) -> None:
        """Start the scheduler."""
        ...
    
    async def stop(self) -> None:
        """Stop the scheduler."""
        ...
    
    def schedule_interval(
        self,
        name: str,
        coro_func: Any,  # TaskCoro
        interval_seconds: int,
        run_immediately: bool = True,
    ) -> None:
        """Schedule a task to run at intervals."""
        ...
    
    def cancel_task(self, name: str) -> bool:
        """Cancel a scheduled task."""
        ...


# =============================================================================
# Notifier Protocol
# =============================================================================

class Notifier(Protocol):
    """Protocol for user notification service."""
    
    async def start(self) -> None:
        """Start the notifier."""
        ...
    
    async def stop(self) -> None:
        """Stop the notifier."""
        ...
    
    async def notify(
        self,
        user_id: int,
        message: str,
        keyboard: Any = None,
    ) -> None:
        """
        Send notification to user.
        
        Args:
            user_id: Target user ID
            message: Message text
            keyboard: Optional keyboard markup
        """
        ...


# =============================================================================
# Scanner Protocol
# =============================================================================

class Scanner(Protocol):
    """Protocol for market scanner."""
    
    async def scan(self, params: ScanParams) -> ScanResult:
        """
        Perform market scan.
        
        Args:
            params: Scan parameters
            
        Returns:
            Scan result with signals
        """
        ...


# =============================================================================
# Model Storage Protocol
# =============================================================================

class ModelStorage(Protocol):
    """Protocol for ML model storage."""
    
    async def load_latest(self) -> Any | None:
        """Load the latest model version."""
        ...
    
    async def save(self, model: Any, version: str | None = None) -> str:
        """Save model and return version/path."""
        ...
    
    async def list_versions(self) -> list[str]:
        """List available model versions."""
        ...


# =============================================================================
# Notification Channel Protocol
# =============================================================================

class NotificationChannel(Protocol):
    """Protocol for notification delivery channel (Telegram, email, etc.)."""
    
    async def send(
        self,
        recipient_id: int,
        message: str,
        **kwargs: Any,
    ) -> bool:
        """
        Send message through the channel.
        
        Args:
            recipient_id: Target recipient
            message: Message content
            **kwargs: Channel-specific options
            
        Returns:
            True if sent successfully
        """
        ...
    
    async def is_available(self) -> bool:
        """Check if channel is available."""
        ...

