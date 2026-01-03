"""
Централизованная конфигурация приложения.

Единственный источник истины для настроек. Все параметры загружаются из .env файла
или переменных окружения.
"""
from __future__ import annotations

from enum import Enum
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Exchange(str, Enum):
    """Поддерживаемые биржи."""
    
    BINANCE = "binance"
    BYBIT = "bybit"
    OKX = "okx"


class MarketType(str, Enum):
    """Типы рынков."""
    
    SPOT = "spot"
    USDT_M = "usdt_m"
    COIN_M = "coin_m"
    PERPETUAL = "perpetual"


class SelectionMode(str, Enum):
    """Режимы отбора инструментов."""
    
    LIQUIDITY = "liquidity"
    VOLATILITY = "volatility"
    AUTO = "auto"


class FrequencyProfile(str, Enum):
    """Профили частоты сигналов."""
    
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"


class SubscriptionLevel(str, Enum):
    """Уровни подписки пользователей."""
    
    FREE = "free"
    PREMIUM = "premium"
    PRO = "pro"
    
    RARE = "rare"
    MODERATE = "moderate"
    FREQUENT = "frequent"


class Settings(BaseSettings):
    """
    Основные настройки приложения.
    
    Все параметры загружаются из .env файла или переменных окружения.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # === Окружение (prod-ready поля) ===
    app_env: Literal["dev", "prod"] = Field(
        default="dev",
        description="Application environment",
    )

    # === Database ===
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

    # === Redis (prod-ready) ===
    redis_url: str = Field(
        default="redis://localhost:6379",
        description="Redis connection URL",
    )

    # === Logging ===
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(
        default="INFO",
        description="Logging level",
    )

    # === Telegram ===
    telegram_token: str = Field(..., description="Telegram Bot API token")

    # === ML (prod-ready naming) ===
    ml_model_path: Path = Field(
        default=Path("models/"),
        description="Path to ML models directory",
    )
    
    # Backward compatibility alias
    @property
    def model_path(self) -> str:
        """Backward compatibility: старое поле model_path."""
        return str(self.ml_model_path)

    default_confidence_threshold: float = Field(
        default=0.52,
        ge=0.0,
        le=1.0,
        description="Default confidence threshold (lowered based on model diagnostics)",
    )
    default_min_rr: float = Field(default=2.0, ge=1.0, description="Default minimum Risk/Reward")

    # === Signal generation ===
    k_sl: float = Field(default=1.5, description="ATR multiplier for Stop Loss")
    k_tp: float = Field(default=3.0, description="ATR multiplier for Take Profit")
    tp1_ratio: float = Field(default=0.33, description="TP1 as fraction of full TP")
    tp2_ratio: float = Field(default=0.66, description="TP2 as fraction of full TP")
    tp3_ratio: float = Field(default=1.0, description="TP3 as fraction of full TP")
    entry_zone_atr_width: float = Field(default=0.5, description="Entry zone width in ATR")

    # === Regime detection ===
    adx_trend_threshold: float = Field(default=25.0, description="ADX threshold for trend")
    atr_high_vol_percentile: float = Field(default=75.0, description="ATR percentile for high vol")
    atr_low_vol_percentile: float = Field(default=25.0, description="ATR percentile for low vol")

    # === Rate limiting ===
    max_notifications_per_minute: int = Field(
        default=10,
        description="Max push notifications per user per minute",
    )

    # === Notification system ===
    notification_retry_max_attempts: int = Field(
        default=5,
        description="Maximum number of retry attempts for failed notifications",
    )
    notification_retry_base_delay_s: float = Field(
        default=1.0,
        description="Base delay in seconds for exponential backoff retry",
    )
    notification_retry_max_delay_s: float = Field(
        default=300.0,
        description="Maximum delay in seconds for exponential backoff retry",
    )
    notification_batch_size: int = Field(
        default=10,
        description="Batch size for processing notifications",
    )
    notification_concurrency_limit: int = Field(
        default=5,
        description="Maximum concurrent notification sends",
    )
    notification_cleanup_days: int = Field(
        default=30,
        description="Number of days to keep delivered notifications before cleanup",
    )
    notification_worker_interval_s: int = Field(
        default=10,
        description="Interval in seconds for notification worker to process queue",
    )

    # === Data collection ===
    history_days: int = Field(default=730, description="Days of history to fetch (2 years)")

    # === Threshold persistence ===
    threshold_config_path: str = Field(
        default="storage/threshold_config.json",
        description="Path to save/load adaptive threshold configuration",
    )
    calibration_history_path: str = Field(
        default="storage/calibration_history.json",
        description="Path to save calibration history",
    )

    # === Backtest cost model ===
    backtest_commission_pct: float = Field(default=0.04, description="Commission per side (%)")
    backtest_slippage_pct: float = Field(default=0.02, description="Slippage estimate (%)")
    backtest_spread_pct: float = Field(default=0.01, description="Spread estimate (%)")
    backtest_funding_rate_8h: float = Field(default=0.01, description="Funding rate per 8h (%)")

    # === Level Up: Decision Flow ===
    # Feature flags for new decision-flow architecture
    level_up_decision_flow_enabled: bool = Field(
        default=False,
        description="Enable new decision-flow pipeline (replaces legacy for output)",
    )
    level_up_decision_flow_shadow: bool = Field(
        default=False,
        description="Run decision-flow in shadow mode (log only, legacy output)",
    )
    level_up_whale_context_lite_enabled: bool = Field(
        default=False,
        description="Enable WhaleContext Lite (public data: funding/OI only)",
    )
    level_up_transition_filter_enabled: bool = Field(
        default=False,
        description="Enable TransitionFilter in MarketRegimeGate",
    )


@lru_cache
def get_settings() -> Settings:
    """Singleton для настроек."""
    return Settings()

