"""
Константы проекта.
Все магические числа и строки должны быть здесь.
"""
from __future__ import annotations

from enum import Enum, IntEnum


class SignalDirection(str, Enum):
    """Направление сигнала."""

    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"  # Модель предсказала отсутствие движения
    NO_TRADE = "NO_TRADE"  # Низкая уверенность модели (confidence < threshold)


class SignalEventType(str, Enum):
    """Тип события сигнала."""

    NEW = "NEW"
    UPDATED = "UPDATED"
    CANCELLED = "CANCELLED"


class RegimeTrend(str, Enum):
    """Тренд рынка."""

    UP = "UP"
    DOWN = "DOWN"
    RANGE = "RANGE"


class RegimeVolatility(str, Enum):
    """Волатильность рынка."""

    HIGH = "HIGH"
    LOW = "LOW"
    NORMAL = "NORMAL"


class TradingSession(IntEnum):
    """Торговые сессии (для context features)."""

    ASIA = 0
    LONDON = 1
    NEW_YORK = 2
    OVERLAP = 3  # перекрытие сессий


class SymbolGroup(IntEnum):
    """Группы символов (для context features)."""

    BTC = 0
    ETH = 1
    MAJOR_ALT = 2  # топ-10 по капе
    ALT = 3


class DecisionBucket(str, Enum):
    """Ведра для категоризации силы решения."""

    STRONG = "STRONG"  # score > 0.35
    NORMAL = "NORMAL"  # 0.20 <= score <= 0.35
    WEAK = "WEAK"  # 0.10 <= score < 0.20


# Маппинг таймфреймов в минуты
TIMEFRAME_MINUTES: dict[str, int] = {
    "1m": 1,
    "5m": 5,
    "15m": 15,
    "1h": 60,
    "4h": 240,
    "1d": 1440,
}

# Маппинг таймфреймов для ccxt
CCXT_TIMEFRAME_MAP: dict[str, str] = {
    "1m": "1m",
    "5m": "5m",
    "15m": "15m",
    "1h": "1h",
    "4h": "4h",
    "1d": "1d",
}

# Названия фичей строго по ТЗ
FEATURE_NAMES: list[str] = [
    # Trend & Structure
    "ema_50_200_ratio",
    "price_ema50_dist",
    "ema50_slope",
    "ema200_slope",
    "hh_hl_flag",
    "bos_flag",
    # Momentum & Volatility
    "rsi_norm",
    "atr_norm",
    "atr_percentile",
    "candle_body_ratio",
    # Volume & Liquidity
    "vol_ratio",
    "vol_delta",
    "oi_change",
    "funding_rate",
    # Market Regime
    "regime_trend",
    "regime_vol",
    "trend_strength",
    # Context
    "timeframe_id",
    "session_id",
    "symbol_group",
]

# Маппинг таймфреймов в ID для фичи timeframe_id
TIMEFRAME_ID_MAP: dict[str, int] = {
    "1m": 0,
    "5m": 1,
    "15m": 2,
    "1h": 3,
    "4h": 4,
    "1d": 5,
}

# Major alts для группировки символов
MAJOR_ALTS: set[str] = {
    "BNB",
    "XRP",
    "ADA",
    "SOL",
    "DOGE",
    "DOT",
    "AVAX",
    "MATIC",
    "LINK",
    "LTC",
}

# Stablecoin/fiat base assets (исключаем из скана)
STABLE_COIN_BASES: set[str] = {
    "USDC",
    "USDT",
    "FDUSD",
    "TUSD",
    "USDE",
    "USDP",
    "DAI",
    "EUR",
    "BUSD",
    "USD",
    "USDD",
    "PYUSD",
    "FRAX",
    "USD1",
    "XUSD",
    "BFUSD",
    "GUSD",
    "PAXG",  # золото, но тоже малоподвижное
}

# Минимальный порог для отбора инструментов (для фильтрации низковолатильных)
MIN_DAILY_VOLUME_USD: float = 1_000_000.0  # $1M минимум

# Пороги для Decision Buckets
DECISION_BUCKET_STRONG_THRESHOLD: float = 0.35
DECISION_BUCKET_NORMAL_THRESHOLD: float = 0.20
DECISION_BUCKET_WEAK_THRESHOLD: float = 0.10

# =============================================================================
# Scanning Configuration (ERROR-21: no magic numbers)
# =============================================================================

# Timeouts (in seconds)
SCAN_FETCH_TIMEOUT_S: float = 30.0  # Timeout for fetching OHLCV data
SCAN_FEATURES_TIMEOUT_S: float = 10.0  # Timeout for feature building
SCAN_GENERATE_TIMEOUT_S: float = 5.0  # Timeout for ML signal generation
SCAN_VALIDATE_TIMEOUT_S: float = 2.0  # Timeout for validation
SCAN_PER_SYMBOL_TIMEOUT_S: float = 60.0  # Overall timeout per symbol

# Concurrency limits
SCAN_MAX_CONCURRENT_REQUESTS: int = 5  # Max parallel requests to exchange

# Retry configuration
SCAN_RETRY_ATTEMPTS: int = 3  # Number of retry attempts
SCAN_RETRY_BASE_DELAY_S: float = 1.0  # Base delay for exponential backoff
SCAN_RETRY_MAX_DELAY_S: float = 10.0  # Maximum delay between retries

# Degradation thresholds
SCAN_DEGRADED_ERROR_RATE: float = 0.3  # Error rate threshold for degraded status

# Rate limiting
SCAN_RATE_LIMIT_DELAY_S: float = 0.1  # Delay between symbol scans

# =============================================================================
# ML Worker Configuration (ERROR-58/59/65: process isolation + timeouts)
# =============================================================================

# Timeouts (in seconds)
ML_WORKER_STARTUP_TIMEOUT_S: float = 30.0  # Timeout for worker process startup
ML_INFERENCE_TIMEOUT_S: float = 10.0  # Timeout for single inference request
ML_WORKER_PING_TIMEOUT_S: float = 5.0  # Timeout for ping/health check
ML_WORKER_SHUTDOWN_TIMEOUT_S: float = 10.0  # Timeout for graceful shutdown

# Restart and degradation policy
ML_WORKER_MAX_RESTARTS_PER_MIN: int = 3  # Max restarts before DEGRADED
ML_WORKER_DEGRADED_AFTER_N_ERRORS: int = 5  # Consecutive errors before DEGRADED
ML_WORKER_RESTART_COOLDOWN_S: float = 5.0  # Cooldown between restarts

# Resource limits
ML_WORKER_MAX_CONCURRENT_REQUESTS: int = 10  # Max parallel inference requests

# Model validation (ERROR-62)
MODEL_FEATURES_COUNT: int = 20  # Expected number of features from FeatureBuilder

# Monitoring thresholds (ERROR-63)
ML_CONFIDENCE_DRIFT_WINDOW_HOURS: int = 24  # Window for drift detection
ML_CONFIDENCE_DRIFT_THRESHOLD: float = 0.15  # Max acceptable confidence deviation
ML_ERROR_RATE_ALERT_THRESHOLD: float = 0.1  # 10% error rate triggers alert

