"""
Type definitions for JSON data structures.

These types provide type-safe alternatives to dict[str, Any] for JSON data,
improving type checking without changing runtime behavior.
"""
from __future__ import annotations

from typing import Union

# JSON primitive types
JsonPrimitive = Union[str, int, float, bool, None]

# Forward reference for recursive types
JsonValue = Union[JsonPrimitive, "JsonObject", "JsonArray"]

# JSON object (dict-like)
JsonObject = dict[str, JsonValue]

# JSON array (list-like)
JsonArray = list[JsonValue]

