"""
Конфигурация приложения.

Все параметры загружаются из переменных окружения или .env файла.
"""
from __future__ import annotations

# Реэкспорт из base_settings
from src.config.base_settings import (
    Exchange,
    FrequencyProfile,
    MarketType,
    SelectionMode,
    Settings,
    SubscriptionLevel,
    get_settings,
)


class TimeframeConfig:
    """Маппинг таймфреймов на горизонт лейблинга и интервалы сканирования."""

    # Горизонт N свечей для labeling (из ТЗ)
    HORIZON_MAP: dict[str, int] = {
        "1m": 60,
        "5m": 30,
        "15m": 20,
        "1h": 12,
        "4h": 6,
        "1d": 3,
    }

    # Интервал сканирования в секундах по частоте
    SCAN_INTERVAL: dict[str, dict[str, int]] = {
        "rare": {
            "1m": 300,
            "5m": 600,
            "15m": 900,
            "1h": 1800,
            "4h": 3600,
            "1d": 7200,
        },
        "moderate": {
            "1m": 120,
            "5m": 300,
            "15m": 600,
            "1h": 900,
            "4h": 1800,
            "1d": 3600,
        },
        "frequent": {
            "1m": 60,
            "5m": 120,
            "15m": 300,
            "1h": 600,
            "4h": 900,
            "1d": 1800,
        },
    }

    # Все поддерживаемые таймфреймы
    ALL_TIMEFRAMES: list[str] = ["1m", "5m", "15m", "1h", "4h", "1d"]

    @classmethod
    def get_horizon(cls, timeframe: str) -> int:
        return cls.HORIZON_MAP.get(timeframe, 12)

    @classmethod
    def get_scan_interval(cls, timeframe: str, frequency: str) -> int:
        return cls.SCAN_INTERVAL.get(frequency, cls.SCAN_INTERVAL["moderate"]).get(timeframe, 600)


class IndicatorConfig:
    """Параметры индикаторов (константы)."""

    EMA_FAST: int = 50
    EMA_SLOW: int = 200
    ATR_PERIOD: int = 14
    RSI_PERIOD: int = 14
    ADX_PERIOD: int = 14
    VOLUME_MA_PERIOD: int = 20
    VWAP_PERIOD: int = 14  # опционально
    SLOPE_PERIOD: int = 5  # для расчета наклона EMA


class LiquidityConfig:
    """Параметры для режима Liquidity."""

    TOP_N_DEFAULT: int = 25
    VOLUME_WEIGHT: float = 0.4
    OI_WEIGHT: float = 0.4
    SPREAD_WEIGHT: float = 0.2  # меньше спред = лучше


class VolatilityConfig:
    """Параметры для режима Volatility."""

    TOP_N_DEFAULT: int = 25
    ATR_PERCENTILE_WEIGHT: float = 0.6
    PRICE_CHANGE_WEIGHT: float = 0.4
    PRICE_CHANGE_WINDOW: int = 24  # свечей


__all__ = [
    # Settings
    "Settings",
    "get_settings",
    "Exchange",
    "MarketType",
    "SelectionMode",
    "FrequencyProfile",
    "SubscriptionLevel",
    "TimeframeConfig",
    "IndicatorConfig",
    "LiquidityConfig",
    "VolatilityConfig",
]
