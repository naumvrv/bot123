"""
Централизованная конфигурация приложения.

DEPRECATED: This module re-exports from src.config.base_settings for backwards compatibility.
New code should import directly from src.config.base_settings or src.config.settings.
"""
from src.config.base_settings import (
    Exchange,
    FrequencyProfile,
    MarketType,
    SelectionMode,
    Settings,
    get_settings,
)

__all__ = [
    "Settings",
    "get_settings",
    "Exchange",
    "MarketType",
    "SelectionMode",
    "FrequencyProfile",
]
