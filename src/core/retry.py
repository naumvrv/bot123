"""
Retry/backoff utilities for handling transient errors.

DEPRECATED: This module re-exports from src.common.retry for backwards compatibility.
New code should import directly from src.common.retry.
"""
from src.common.retry import (
    RetryStats,
    is_retryable_error,
    with_retry,
)

__all__ = [
    "with_retry",
    "is_retryable_error",
    "RetryStats",
]
