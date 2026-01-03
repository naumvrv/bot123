"""
Модуль хранения данных.

Примечание: Candle, DerivativesMetrics, InstrumentsSnapshot, CandleRepository
помечены как DEPRECATED (forbid_market_data_cache). Таблицы удалены миграцией.
"""
from src.storage.database import (
    AsyncSessionLocal,
    SyncSessionLocal,
    get_async_session,
    get_sync_session,
    init_db,
)
from src.storage.models import (
    BacktestRun,
    Base,
    Candle,  # DEPRECATED
    DerivativesMetrics,  # DEPRECATED
    InstrumentsSnapshot,  # DEPRECATED
    ModelVersion,
    Signal,
    SignalEvent,
    User,
    UserProfile,
    UserSettings,
    UserSignalAction,
    UserSubscription,
)
from src.storage.repositories import (
    CandleRepository,  # DEPRECATED
    SignalRepository,
    UserRepository,
    UserProfileRepository,
    UserSignalActionRepository,
    WatchlistRepository,
)

__all__ = [
    # Database
    "AsyncSessionLocal",
    "SyncSessionLocal",
    "get_async_session",
    "get_sync_session",
    "init_db",
    # Models
    "Base",
    "User",
    "UserSettings",
    "UserProfile",
    "UserSubscription",
    "UserSignalAction",
    "Signal",
    "SignalEvent",
    "ModelVersion",
    "BacktestRun",
    # DEPRECATED models (tables dropped, kept for compatibility)
    "InstrumentsSnapshot",
    "Candle",
    "DerivativesMetrics",
    # Repositories
    "UserRepository",
    "UserProfileRepository",
    "UserSignalActionRepository",
    "WatchlistRepository",
    "SignalRepository",
    # DEPRECATED repository
    "CandleRepository",
]

