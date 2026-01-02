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

