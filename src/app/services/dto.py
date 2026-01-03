"""
Data Transfer Objects для Application Services.

DTO используются для передачи данных между слоями без зависимости от конкретных реализаций.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from src.config import Exchange, FrequencyProfile, MarketType, SelectionMode, SignalDirection


# ==================== Базовые DTO ====================

@dataclass
class UserCommand:
    """Базовый DTO для команд пользователя."""
    user_id: int
    command: str
    params: dict[str, Any] = field(default_factory=dict)
    request_id: str = ""
    timestamp: datetime = field(default_factory=datetime.now)


# ==================== User Service DTO ====================

@dataclass
class RegisterUserRequest:
    """Запрос на регистрацию пользователя."""
    tg_user_id: int
    username: str | None = None
    first_name: str | None = None
    last_name: str | None = None


@dataclass
class RegisterUserResponse:
    """Ответ на регистрацию пользователя."""
    success: bool
    user_id: int
    is_new_user: bool
    error: str | None = None


@dataclass
class GetUserProfileRequest:
    """Запрос на получение профиля пользователя."""
    user_id: int


@dataclass
class GetUserProfileResponse:
    """Ответ с профилем пользователя."""
    success: bool
    user_id: int
    username: str | None = None
    interface_level: str = "standard"
    error: str | None = None


# ==================== Scan Service DTO ====================

@dataclass
class ScanRequest:
    """Запрос на сканирование рынка."""
    user_id: int
    exchange: Exchange
    market_type: MarketType
    mode: SelectionMode
    timeframes: list[str]
    top_n: int
    confidence_threshold: float
    min_rr: float
    regime_filter_enabled: bool
    request_id: str = ""


@dataclass
class SignalDTO:
    """DTO для торгового сигнала."""
    symbol: str
    timeframe: str
    direction: SignalDirection
    confidence: float
    entry_price: float
    entry_zone_low: float
    entry_zone_high: float
    stop_loss: float
    tp1: float
    tp2: float | None = None
    tp3: float | None = None
    risk_reward: float = 0.0
    regime_trend: str | None = None
    regime_volatility: str | None = None
    reason: list[str] = field(default_factory=list)
    model_version: str | None = None


@dataclass
class ScanSummaryDTO:
    """DTO для сводки сканирования."""
    signals_count: int = 0
    symbols_scanned: int = 0
    duration_seconds: float = 0.0
    stats_by_tf: dict[str, dict[str, int]] = field(default_factory=dict)
    debug_stats: dict[str, int] = field(default_factory=dict)


@dataclass
class ScanResponse:
    """Ответ на запрос сканирования."""
    success: bool
    signals: list[SignalDTO] = field(default_factory=list)
    summary: ScanSummaryDTO = field(default_factory=lambda: ScanSummaryDTO())
    error: str | None = None


# ==================== Settings Service DTO ====================

@dataclass
class GetSettingsRequest:
    """Запрос на получение настроек."""
    user_id: int


@dataclass
class SettingsDTO:
    """DTO для настроек пользователя."""
    exchange: Exchange
    market_type: MarketType
    selection_mode: SelectionMode
    timeframes: list[str]
    top_n: int
    confidence_threshold: float
    min_rr: float
    regime_filter_enabled: bool
    frequency_profile: FrequencyProfile = FrequencyProfile.MODERATE
    auto_subscribe: bool = True


@dataclass
class GetSettingsResponse:
    """Ответ с настройками."""
    success: bool
    settings: SettingsDTO | None = None
    error: str | None = None


@dataclass
class UpdateSettingsRequest:
    """Запрос на обновление настроек."""
    user_id: int
    exchange: Exchange | None = None
    market_type: MarketType | None = None
    selection_mode: SelectionMode | None = None
    timeframes: list[str] | None = None
    top_n: int | None = None
    confidence_threshold: float | None = None
    min_rr: float | None = None
    regime_filter_enabled: bool | None = None
    frequency_profile: FrequencyProfile | None = None
    auto_subscribe: bool | None = None


@dataclass
class UpdateSettingsResponse:
    """Ответ на обновление настроек."""
    success: bool
    settings: SettingsDTO | None = None
    error: str | None = None


# ==================== Subscription Service DTO ====================

@dataclass
class SubscriptionDTO:
    """DTO для подписки."""
    id: int
    symbol: str
    timeframe: str
    is_active: bool


@dataclass
class GetSubscriptionsRequest:
    """Запрос на получение подписок."""
    user_id: int


@dataclass
class GetSubscriptionsResponse:
    """Ответ с подписками."""
    success: bool
    subscriptions: list[SubscriptionDTO] = field(default_factory=list)
    error: str | None = None


@dataclass
class AddSubscriptionRequest:
    """Запрос на добавление подписки."""
    user_id: int
    symbol: str
    timeframe: str


@dataclass
class AddSubscriptionResponse:
    """Ответ на добавление подписки."""
    success: bool
    subscription: SubscriptionDTO | None = None
    error: str | None = None


@dataclass
class RemoveSubscriptionRequest:
    """Запрос на удаление подписки."""
    user_id: int
    symbol: str
    timeframe: str


@dataclass
class RemoveSubscriptionResponse:
    """Ответ на удаление подписки."""
    success: bool
    error: str | None = None


# ==================== Watchlist Service DTO ====================

@dataclass
class WatchlistSymbolDTO:
    """DTO для символа в watchlist."""
    symbol: str
    added_at: datetime


@dataclass
class GetWatchlistRequest:
    """Запрос на получение watchlist."""
    user_id: int


@dataclass
class UserWatchlistDTO:
    """DTO для watchlist пользователя."""
    id: int
    user_id: int
    symbols: list[str]
    timeframes: list[str]
    is_active: bool


@dataclass
class GetWatchlistResponse:
    """Ответ с watchlist."""
    success: bool
    watchlist: UserWatchlistDTO | None = None
    error: str | None = None


@dataclass
class AddWatchlistSymbolRequest:
    """Запрос на добавление символа в watchlist."""
    user_id: int
    symbol: str


@dataclass
class AddWatchlistSymbolResponse:
    """Ответ на добавление символа."""
    success: bool
    symbol: str | None = None
    error: str | None = None


@dataclass
class RemoveWatchlistSymbolRequest:
    """Запрос на удаление символа из watchlist."""
    user_id: int
    symbol: str


@dataclass
class RemoveWatchlistSymbolResponse:
    """Ответ на удаление символа."""
    success: bool
    error: str | None = None


@dataclass
class UpdateWatchlistTimeframesRequest:
    """Запрос на обновление таймфреймов watchlist."""
    user_id: int
    timeframes: list[str]


@dataclass
class UpdateWatchlistTimeframesResponse:
    """Ответ на обновление таймфреймов."""
    success: bool
    error: str | None = None


@dataclass
class SetWatchlistActivityRequest:
    """Запрос на изменение активности watchlist."""
    user_id: int
    is_active: bool


@dataclass
class SetWatchlistActivityResponse:
    """Ответ на изменение активности."""
    success: bool
    error: str | None = None


# ==================== Stats Service DTO ====================

@dataclass
class UserStatsDTO:
    """DTO для статистики пользователя."""
    total_signals: int = 0
    active_signals: int = 0
    subscriptions_count: int = 0
    watchlist_count: int = 0
    last_scan_at: datetime | None = None
    total_received: int = 0
    total_used: int = 0
    tp_count: int = 0
    sl_count: int = 0


@dataclass
class GetUserStatsRequest:
    """Запрос на получение статистики."""
    user_id: int


@dataclass
class GetUserStatsResponse:
    """Ответ со статистикой."""
    success: bool
    stats: UserStatsDTO | None = None
    error: str | None = None

