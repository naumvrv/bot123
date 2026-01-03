"""
Logging utilities.

DEPRECATED: This module re-exports from src.common.logging for backwards compatibility.
New code should import directly from src.common.logging.
"""
from src.common.logging.context import bind_request_id, get_request_id, request_id_var

__all__ = [
    "request_id_var",
    "get_request_id",
    "bind_request_id",
]
