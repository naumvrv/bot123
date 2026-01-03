"""
Retry/backoff utilities for handling transient errors.

Provides exponential backoff retry logic for network operations.
Addresses ERROR-22 by implementing proper error handling policies.
"""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, TypeVar

from src.config.constants import (
    SCAN_RETRY_ATTEMPTS,
    SCAN_RETRY_BASE_DELAY_S,
    SCAN_RETRY_MAX_DELAY_S,
)

if TYPE_CHECKING:
    from loguru import Logger


def _get_logger() -> "Logger":
    """Get logger lazily to avoid circular import."""
    from src.config import get_logger
    return get_logger(__name__)

T = TypeVar("T")


def is_retryable_error(exc: Exception) -> bool:
    """
    Check if an exception is retryable (transient network/exchange error).
    
    Args:
        exc: The exception to check
        
    Returns:
        True if the error is likely transient and should be retried
    """
    # Check for common transient error types
    exc_name = type(exc).__name__
    exc_str = str(exc).lower()
    
    # ccxt-specific transient errors
    retryable_types = {
        "NetworkError",
        "RequestTimeout",
        "ExchangeNotAvailable",
        "DDoSProtection",
        "RateLimitExceeded",
        "ConnectionError",
        "TimeoutError",
    }
    
    if exc_name in retryable_types:
        return True
    
    # Check for common transient error messages
    retryable_messages = [
        "timeout",
        "timed out",
        "connection reset",
        "connection refused",
        "temporarily unavailable",
        "rate limit",
        "too many requests",
        "503",
        "502",
        "504",
        "429",
    ]
    
    for msg in retryable_messages:
        if msg in exc_str:
            return True
    
    # Check for asyncio.TimeoutError
    if isinstance(exc, asyncio.TimeoutError):
        return True
    
    # Check for OSError subclasses (network issues)
    if isinstance(exc, (ConnectionError, OSError)):
        return True
    
    return False


async def with_retry(
    coro_factory: Callable[[], Awaitable[T]],
    *,
    attempts: int = SCAN_RETRY_ATTEMPTS,
    base_delay_s: float = SCAN_RETRY_BASE_DELAY_S,
    max_delay_s: float = SCAN_RETRY_MAX_DELAY_S,
    is_retryable: Callable[[Exception], bool] = is_retryable_error,
    operation_name: str = "operation",
) -> T:
    """
    Execute an async operation with exponential backoff retry.
    
    Args:
        coro_factory: Factory function that creates the coroutine to execute.
                      Must be a callable that returns a new coroutine each time.
        attempts: Maximum number of attempts (default from constants)
        base_delay_s: Base delay for exponential backoff
        max_delay_s: Maximum delay between retries
        is_retryable: Function to determine if an error is retryable
        operation_name: Name of operation for logging
        
    Returns:
        Result of the coroutine
        
    Raises:
        The last exception if all retries are exhausted
        
    Example:
        ```python
        async def fetch_data():
            return await collector.fetch_ohlcv(symbol, timeframe)
        
        result = await with_retry(
            fetch_data,
            attempts=3,
            operation_name="fetch_ohlcv"
        )
        ```
    """
    last_exception: Exception | None = None
    
    for attempt in range(1, attempts + 1):
        try:
            return await coro_factory()
        except Exception as e:
            last_exception = e
            
            if not is_retryable(e) or attempt == attempts:
                # Non-retryable error or last attempt
                if attempt > 1:
                    _get_logger().warning(
                        f"{operation_name}: failed after {attempt} attempts: {e}"
                    )
                raise
            
            # Calculate delay with exponential backoff
            delay = min(base_delay_s * (2 ** (attempt - 1)), max_delay_s)
            
            _get_logger().debug(
                f"{operation_name}: attempt {attempt}/{attempts} failed: {e}. "
                f"Retrying in {delay:.1f}s..."
            )
            
            await asyncio.sleep(delay)
    
    # Should not reach here, but just in case
    if last_exception:
        raise last_exception
    raise RuntimeError("Unexpected state in retry loop")


class RetryStats:
    """Track retry statistics for monitoring."""
    
    def __init__(self) -> None:
        self.total_calls: int = 0
        self.successful: int = 0
        self.retried: int = 0
        self.failed: int = 0
        self.total_retries: int = 0
    
    def record_success(self, retries: int = 0) -> None:
        """Record a successful call."""
        self.total_calls += 1
        self.successful += 1
        if retries > 0:
            self.retried += 1
            self.total_retries += retries
    
    def record_failure(self, retries: int = 0) -> None:
        """Record a failed call."""
        self.total_calls += 1
        self.failed += 1
        self.total_retries += retries
    
    @property
    def retry_rate(self) -> float:
        """Get the retry rate."""
        if self.total_calls == 0:
            return 0.0
        return self.retried / self.total_calls
    
    @property
    def failure_rate(self) -> float:
        """Get the failure rate."""
        if self.total_calls == 0:
            return 0.0
        return self.failed / self.total_calls

