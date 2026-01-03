"""
Type definitions for JSON data structures.

DEPRECATED: This module re-exports from src.common.types.json for backwards compatibility.
New code should import directly from src.common.types.json.
"""
from src.common.types.json import JsonArray, JsonObject, JsonPrimitive, JsonValue

__all__ = [
    "JsonPrimitive",
    "JsonValue",
    "JsonObject",
    "JsonArray",
]
