"""
Core type definitions.

DEPRECATED: This module re-exports from src.common.types for backwards compatibility.
New code should import directly from src.common.types.
"""
from src.common.types.json import JsonArray, JsonObject, JsonPrimitive, JsonValue

__all__ = [
    "JsonPrimitive",
    "JsonValue",
    "JsonObject",
    "JsonArray",
]
