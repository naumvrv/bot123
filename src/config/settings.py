"""
Конфигурация приложения.
Все параметры загружаются из переменных окружения или .env файла.
"""
from __future__ import annotations

from enum import Enum
from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Exchange(str, Enum):
    BINANCE = "binance"
    BYBIT = "bybit"
    OKX = "okx"


class MarketType(str, Enum):
    SPOT = "spot"
    USDT_M = "usdt_m"
    COIN_M = "coin_m"
    PERPETUAL = "perpetual"


class SelectionMode(str, Enum):
    LIQUIDITY = "liquidity"
    VOLATILITY = "volatility"
    AUTO = "auto"


class FrequencyProfile(str, Enum):
    RARE = "rare"
    MODERATE = "moderate"
    FREQUENT = "frequent"


class Settings(BaseSettings):
    """Основные настройки приложения."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Telegram
    telegram_token: str = Field(..., description="Telegram Bot API token")

    # Database
    database_url: str = Field(
        default="postgresql://postgres:postgres@localhost:5432/crypto_bot",
        description="PostgreSQL connection URL",
    )
    db_pool_size: int = Field(default=10, description="Database connection pool size")
    db_max_overflow: int = Field(default=20, description="Database max overflow connections")
    db_pool_timeout: int = Field(default=30, description="Database pool timeout in seconds")
    db_pool_recycle: int = Field(default=3600, description="Database pool recycle time in seconds")
    db_retry_max_attempts: int = Field(default=3, description="Max retry attempts for DB operations")
    db_retry_delay: float = Field(default=1.0, description="Retry delay in seconds")

    # Logging
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # ML
    model_path: str = Field(default="models/", description="Path to ML models")
    default_confidence_threshold: float = Field(default=0.52, ge=0.0, le=1.0)  # Снижен с 0.6 для соответствия реальным вероятностям модели
    default_min_rr: float = Field(default=2.0, ge=1.0)

    # Signal generation
    k_sl: float = Field(default=1.5, description="ATR multiplier for Stop Loss")
    k_tp: float = Field(default=3.0, description="ATR multiplier for Take Profit")
    tp1_ratio: float = Field(default=0.33, description="TP1 as fraction of full TP")
    tp2_ratio: float = Field(default=0.66, description="TP2 as fraction of full TP")
    tp3_ratio: float = Field(default=1.0, description="TP3 as fraction of full TP")
    entry_zone_atr_width: float = Field(default=0.5, description="Entry zone width in ATR")

    # Regime detection
    adx_trend_threshold: float = Field(default=25.0, description="ADX threshold for trend")
    atr_high_vol_percentile: float = Field(default=75.0, description="ATR percentile for high vol")
    atr_low_vol_percentile: float = Field(default=25.0, description="ATR percentile for low vol")

    # Rate limiting
    max_notifications_per_minute: int = Field(default=10, description="Max push per user/min")

    # Data collection
    history_days: int = Field(default=730, description="Days of history to fetch (2 years)")

    # Threshold persistence
    threshold_config_path: str = Field(
        default="storage/threshold_config.json",
        description="Path to save/load adaptive threshold configuration",
    )
    calibration_history_path: str = Field(
        default="storage/calibration_history.json",
        description="Path to save calibration history",
    )

    # Backtest cost model
    backtest_commission_pct: float = Field(default=0.04, description="Commission per side (%)")
    backtest_slippage_pct: float = Field(default=0.02, description="Slippage estimate (%)")
    backtest_spread_pct: float = Field(default=0.01, description="Spread estimate (%)")
    backtest_funding_rate_8h: float = Field(default=0.01, description="Funding rate per 8h (%)")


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


@lru_cache
def get_settings() -> Settings:
    """Singleton для настроек."""
    return Settings()

