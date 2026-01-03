"""
Common utilities package.

Contains shared utilities that can be used across the application:
- logging: request context and structured logging
- retry: exponential backoff retry logic
- types: shared type definitions (JSON, etc.)
"""
from src.common.logging import bind_request_id, get_request_id, request_id_var
from src.common.retry import RetryStats, is_retryable_error, with_retry
from src.common.types import JsonArray, JsonObject, JsonPrimitive, JsonValue

__all__ = [
    # Logging
    "request_id_var",
    "get_request_id",
    "bind_request_id",
    # Retry
    "with_retry",
    "is_retryable_error",
    "RetryStats",
    # Types
    "JsonPrimitive",
    "JsonValue",
    "JsonObject",
    "JsonArray",
]

