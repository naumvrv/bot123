"""
SQLAlchemy ORM модели.
"""
from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from src.config import (
    Exchange,
    FrequencyProfile,
    MarketType,
    RegimeTrend,
    RegimeVolatility,
    SelectionMode,
    SignalDirection,
    SignalEventType,
)
from src.core.types import JsonArray, JsonObject


class Base(DeclarativeBase):
    """Базовый класс для всех моделей."""

    pass


class User(Base):
    """Пользователь Telegram."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tg_user_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False, index=True)
    username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    first_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), onupdate=lambda: datetime.now(UTC).replace(tzinfo=None), nullable=False
    )

    # Relationships
    settings: Mapped[UserSettings] = relationship(
        "UserSettings", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    subscriptions: Mapped[list[UserSubscription]] = relationship(
        "UserSubscription", back_populates="user", cascade="all, delete-orphan"
    )
    profile: Mapped["UserProfile | None"] = relationship(
        "UserProfile", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    watchlist: Mapped["UserWatchlist | None"] = relationship(
        "UserWatchlist", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    notification_subscriptions: Mapped[list["NotificationSubscription"]] = relationship(
        "NotificationSubscription", back_populates="user", cascade="all, delete-orphan"
    )


class UserSettings(Base):
    """Настройки пользователя."""

    __tablename__ = "user_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), unique=True, nullable=False)

    # Биржа и рынок
    exchange: Mapped[Exchange] = mapped_column(
        Enum(Exchange), default=Exchange.BINANCE, nullable=False
    )
    market_type: Mapped[MarketType] = mapped_column(
        Enum(MarketType), default=MarketType.SPOT, nullable=False
    )

    # Режим отбора инструментов
    selection_mode: Mapped[SelectionMode] = mapped_column(
        Enum(SelectionMode), default=SelectionMode.LIQUIDITY, nullable=False
    )

    # Таймфреймы (JSON список)
    # По умолчанию только 1h — модель обучена на 1h и там показывает лучшие результаты
    timeframes: Mapped[list[str]] = mapped_column(
        JSON, default=["1h"], nullable=False
    )

    # Частота сигналов
    frequency_profile: Mapped[FrequencyProfile] = mapped_column(
        Enum(FrequencyProfile), default=FrequencyProfile.MODERATE, nullable=False
    )

    # Пороги (снижен с 0.6 до 0.52 на основе диагностики модели)
    confidence_threshold: Mapped[float] = mapped_column(Float, default=0.52, nullable=False)
    min_rr: Mapped[float] = mapped_column(Float, default=2.0, nullable=False)

    # Фильтры
    regime_filter_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Авто-подписка
    auto_subscribe: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    top_n: Mapped[int] = mapped_column(Integer, default=25, nullable=False)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), onupdate=lambda: datetime.now(UTC).replace(tzinfo=None), nullable=False
    )

    # Relationship
    user: Mapped[User] = relationship("User", back_populates="settings")


class UserSubscription(Base):
    """Подписка пользователя на инструмент."""

    __tablename__ = "user_subscriptions"
    __table_args__ = (
        UniqueConstraint("user_id", "symbol", name="uq_user_symbol"),
        Index("ix_user_subscriptions_user_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    symbol: Mapped[str] = mapped_column(String(50), nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Переопределение таймфреймов (если null — наследуется от user_settings)
    timeframes_override: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), nullable=False)

    # Relationship
    user: Mapped[User] = relationship("User", back_populates="subscriptions")


class UserProfile(Base):
    """Профиль пользователя с настройками интерфейса."""

    __tablename__ = "user_profiles"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_user_profile_user_id"),
        Index("ix_user_profiles_user_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), unique=True, nullable=False)

    # Уровень интерфейса
    interface_level: Mapped[str] = mapped_column(
        String(20), default="beginner", nullable=False
    )  # "beginner" | "advanced" | "pro"

    # Профиль риска
    risk_profile: Mapped[str] = mapped_column(
        String(20), default="balanced", nullable=False
    )  # "conservative" | "balanced" | "aggressive"

    # Предпочтения
    preferred_timeframes: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False
    )  # список таймфреймов, пустой = все
    preferred_symbols: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False
    )  # список символов, пустой = все

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
        nullable=False,
    )

    # Режим анализа
    analysis_mode: Mapped[str] = mapped_column(
        String(20), default="market_scan", nullable=False
    )  # "market_scan" | "watchlist" | "both"

    # Relationship
    user: Mapped[User] = relationship("User", back_populates="profile")


class UserWatchlist(Base):
    """Список отслеживаемых пар пользователя."""

    __tablename__ = "user_watchlists"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_user_watchlist_user_id"),
        Index("ix_user_watchlists_user_id", "user_id"),
        Index("ix_user_watchlists_active", "is_active"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), unique=True, nullable=False)

    # Список отслеживаемых пар
    symbols: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False
    )  # ["ETH/USDT", "BTC/USDT"]

    # Таймфреймы для отслеживания
    timeframes: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False
    )  # ["15m", "1h"], пустой = все из user_settings

    # Включено/выключено отслеживание
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
        nullable=False,
    )

    # Relationship
    user: Mapped[User] = relationship("User", back_populates="watchlist")


class InstrumentsSnapshot(Base):
    """
    DEPRECATED: Снимок отобранных инструментов по режиму.
    
    Эта таблица больше не используется (forbid_market_data_cache).
    Данные инструментов получаются напрямую из API биржи.
    Таблица удалена миграцией 20260103_drop_market_cache.
    """

    __tablename__ = "instruments_snapshots"
    __table_args__ = (
        Index("ix_instruments_snapshot_lookup", "exchange", "market_type", "mode"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    exchange: Mapped[Exchange] = mapped_column(Enum(Exchange), nullable=False)
    market_type: Mapped[MarketType] = mapped_column(Enum(MarketType), nullable=False)
    mode: Mapped[SelectionMode] = mapped_column(Enum(SelectionMode), nullable=False)

    # Ранжированный список символов с scores
    ranked_symbols: Mapped[JsonArray] = mapped_column(JSON, nullable=False)

    computed_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), nullable=False)


class Candle(Base):
    """
    DEPRECATED: OHLCV свеча.
    
    Эта таблица больше не используется (forbid_market_data_cache).
    Свечи получаются напрямую из API биржи во время расчётов.
    Таблица удалена миграцией 20260103_drop_market_cache.
    """

    __tablename__ = "candles"
    __table_args__ = (
        UniqueConstraint("exchange", "market_type", "symbol", "timeframe", "timestamp", name="uq_candle"),
        Index("ix_candles_lookup", "exchange", "market_type", "symbol", "timeframe", "timestamp"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    exchange: Mapped[Exchange] = mapped_column(Enum(Exchange), nullable=False)
    market_type: Mapped[MarketType] = mapped_column(Enum(MarketType), nullable=False)
    symbol: Mapped[str] = mapped_column(String(50), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(10), nullable=False)

    timestamp: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    open: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    high: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    low: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    close: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    volume: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)


class DerivativesMetrics(Base):
    """
    DEPRECATED: Метрики деривативов (OI, funding rate).
    
    Эта таблица больше не используется (forbid_market_data_cache).
    Метрики получаются напрямую из API биржи во время расчётов.
    Таблица удалена миграцией 20260103_drop_market_cache.
    """

    __tablename__ = "derivatives_metrics"
    __table_args__ = (
        UniqueConstraint("exchange", "symbol", "timestamp", name="uq_derivatives_metrics"),
        Index("ix_derivatives_metrics_lookup", "exchange", "symbol", "timestamp"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    exchange: Mapped[Exchange] = mapped_column(Enum(Exchange), nullable=False)
    symbol: Mapped[str] = mapped_column(String(50), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    open_interest: Mapped[Decimal | None] = mapped_column(Numeric(24, 8), nullable=True)
    funding_rate: Mapped[Decimal | None] = mapped_column(Numeric(24, 8), nullable=True)


class Signal(Base):
    """Активный торговый сигнал."""

    __tablename__ = "signals"
    __table_args__ = (
        # Partial unique index for active signals only (allows storing history)
        # Created via Alembic migration: CREATE UNIQUE INDEX ... WHERE is_active = true
        Index("ix_signals_active", "is_active"),
        # CHECK constraints for domain validation (created via migration)
        # ck_signals_confidence: confidence BETWEEN 0 AND 1
        # ck_signals_risk_reward: risk_reward >= 0
        # ck_signals_entry_price: entry_price > 0
        # ck_signals_stop_loss, ck_signals_tp1, ck_signals_tp2, ck_signals_tp3: > 0
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    exchange: Mapped[Exchange] = mapped_column(Enum(Exchange), nullable=False)
    market_type: Mapped[MarketType] = mapped_column(Enum(MarketType), nullable=False)
    symbol: Mapped[str] = mapped_column(String(50), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(10), nullable=False)

    direction: Mapped[SignalDirection] = mapped_column(Enum(SignalDirection), nullable=False)

    # Entry zone
    entry_price: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    entry_zone_low: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    entry_zone_high: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)

    # Stop Loss
    stop_loss: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)

    # Take Profits
    tp1: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    tp2: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    tp3: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)

    # Метрики
    risk_reward: Mapped[float] = mapped_column(Float, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)

    # Regime
    regime_trend: Mapped[RegimeTrend] = mapped_column(Enum(RegimeTrend), nullable=False)
    regime_volatility: Mapped[RegimeVolatility] = mapped_column(Enum(RegimeVolatility), nullable=False)

    # Reason (JSON: список фактов)
    reason: Mapped[list[str]] = mapped_column(JSON, nullable=False)

    # Features snapshot (опционально)
    features_snapshot: Mapped[JsonObject | None] = mapped_column(JSON, nullable=True)

    # Model
    model_version: Mapped[str] = mapped_column(String(50), nullable=False)

    # Status
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Outcome tracking (для калибровки модели)
    outcome: Mapped[str | None] = mapped_column(String(20), nullable=True)  # "tp", "sl", "expired"
    actual_pnl_pct: Mapped[float | None] = mapped_column(Float, nullable=True)  # Фактический P&L в %
    exit_price: Mapped[Decimal | None] = mapped_column(Numeric(24, 8), nullable=True)  # Цена выхода
    exit_time: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # Время выхода

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), onupdate=lambda: datetime.now(UTC).replace(tzinfo=None), nullable=False
    )

    # Relationship
    events: Mapped[list[SignalEvent]] = relationship(
        "SignalEvent", back_populates="signal", cascade="all, delete-orphan"
    )


class SignalEvent(Base):
    """История событий сигнала."""

    __tablename__ = "signal_events"
    __table_args__ = (Index("ix_signal_events_signal_id", "signal_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    signal_id: Mapped[int] = mapped_column(Integer, ForeignKey("signals.id"), nullable=False)

    event_type: Mapped[SignalEventType] = mapped_column(Enum(SignalEventType), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Snapshot на момент события
    snapshot: Mapped[JsonObject | None] = mapped_column(JSON, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), nullable=False)

    # Relationship
    signal: Mapped[Signal] = relationship("Signal", back_populates="events")


class UserSignalAction(Base):
    """Действие пользователя по сигналу (FOLLOW/IGNORE)."""

    __tablename__ = "user_signal_actions"
    __table_args__ = (
        UniqueConstraint("user_id", "signal_id", name="uq_user_signal_action"),
        Index("ix_user_signal_actions_user_id", "user_id"),
        Index("ix_user_signal_actions_signal_id", "signal_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    signal_id: Mapped[int] = mapped_column(Integer, ForeignKey("signals.id"), nullable=False)

    # Действие: "FOLLOW" | "IGNORE"
    action: Mapped[str] = mapped_column(String(20), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), nullable=False
    )

    # Relationships
    user: Mapped[User] = relationship("User")
    signal: Mapped[Signal] = relationship("Signal")


class ModelVersion(Base):
    """Версии ML моделей."""

    __tablename__ = "model_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    model_type: Mapped[str] = mapped_column(String(50), nullable=False)  # lightgbm, random_forest

    # Путь к файлу модели
    artifact_path: Mapped[str] = mapped_column(String(500), nullable=False)

    # Метрики
    metrics: Mapped[JsonObject] = mapped_column(JSON, nullable=False)

    # Параметры обучения
    train_params: Mapped[JsonObject | None] = mapped_column(JSON, nullable=True)

    # Период данных
    train_start: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    train_end: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), nullable=False)


class BacktestRun(Base):
    """Результаты бэктеста."""

    __tablename__ = "backtest_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Параметры
    exchange: Mapped[Exchange] = mapped_column(Enum(Exchange), nullable=False)
    market_type: Mapped[MarketType] = mapped_column(Enum(MarketType), nullable=False)
    symbol: Mapped[str | None] = mapped_column(String(50), nullable=True)  # null = all
    timeframe: Mapped[str | None] = mapped_column(String(10), nullable=True)  # null = all

    # Период
    start_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    end_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    # Параметры labeling
    k_sl: Mapped[float] = mapped_column(Float, nullable=False)
    k_tp: Mapped[float] = mapped_column(Float, nullable=False)

    # Model version
    model_version: Mapped[str | None] = mapped_column(String(50), nullable=True)

    # Агрегированные метрики
    total_signals: Mapped[int] = mapped_column(Integer, nullable=False)
    win_count: Mapped[int] = mapped_column(Integer, nullable=False)
    loss_count: Mapped[int] = mapped_column(Integer, nullable=False)
    hold_count: Mapped[int] = mapped_column(Integer, nullable=False)

    winrate: Mapped[float] = mapped_column(Float, nullable=False)
    expectancy: Mapped[float] = mapped_column(Float, nullable=False)
    avg_rr: Mapped[float] = mapped_column(Float, nullable=False)
    max_drawdown: Mapped[float] = mapped_column(Float, nullable=False)
    profit_factor: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Детальные метрики
    metrics_by_timeframe: Mapped[JsonObject | None] = mapped_column(JSON, nullable=True)
    metrics_by_regime: Mapped[JsonObject | None] = mapped_column(JSON, nullable=True)
    confidence_vs_outcome: Mapped[JsonObject | None] = mapped_column(JSON, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), nullable=False)


class ModelDecision(Base):
    """Логирование решений ML модели для анализа ошибок."""

    __tablename__ = "model_decisions"
    __table_args__ = (
        Index("ix_model_decisions_lookup", "symbol", "timeframe", "timestamp"),
        Index("ix_model_decisions_outcome", "actual_outcome"),
        Index("ix_model_decisions_model", "model_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Контекст предсказания
    timestamp: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    symbol: Mapped[str] = mapped_column(String(50), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(10), nullable=False)
    exchange: Mapped[Exchange] = mapped_column(Enum(Exchange), nullable=False)
    market_type: Mapped[MarketType] = mapped_column(Enum(MarketType), nullable=False)

    # Режим рынка на момент предсказания
    regime_trend: Mapped[RegimeTrend] = mapped_column(Enum(RegimeTrend), nullable=False)
    regime_volatility: Mapped[RegimeVolatility] = mapped_column(Enum(RegimeVolatility), nullable=False)

    # Предсказание модели
    predicted_direction: Mapped[SignalDirection] = mapped_column(Enum(SignalDirection), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    probabilities: Mapped[dict[str, float]] = mapped_column(JSON, nullable=False)

    # Уровни входа/выхода
    entry_price: Mapped[float] = mapped_column(Float, nullable=False)
    stop_loss: Mapped[float] = mapped_column(Float, nullable=False)
    take_profit: Mapped[float] = mapped_column(Float, nullable=False)

    # Результат (заполняется после истечения horizon)
    actual_outcome: Mapped[str | None] = mapped_column(String(20), nullable=True)  # tp, sl, hold, expired
    outcome_pnl: Mapped[float | None] = mapped_column(Float, nullable=True)
    outcome_timestamp: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Тип ошибки (рассчитывается после outcome)
    error_type: Mapped[str | None] = mapped_column(String(30), nullable=True)  # correct, false_positive, false_negative

    # Дополнительные метрики
    max_favorable_excursion: Mapped[float | None] = mapped_column(Float, nullable=True)  # MFE
    max_adverse_excursion: Mapped[float | None] = mapped_column(Float, nullable=True)  # MAE

    # Features snapshot (опционально для анализа)
    features_snapshot: Mapped[JsonObject | None] = mapped_column(JSON, nullable=True)

    # Модель
    model_version: Mapped[str] = mapped_column(String(50), nullable=False)

    # Метаданные
    horizon_candles: Mapped[int] = mapped_column(Integer, nullable=False)
    threshold_used: Mapped[float] = mapped_column(Float, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), onupdate=lambda: datetime.now(UTC).replace(tzinfo=None), nullable=False
    )


class ThresholdConfig(Base):
    """Конфигурация адаптивных порогов confidence."""

    __tablename__ = "threshold_configs"
    __table_args__ = (
        UniqueConstraint("symbol_group", "timeframe", "regime_key", name="uq_threshold_config"),
        Index("ix_threshold_configs_lookup", "symbol_group", "timeframe", "regime_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Ключи группировки
    symbol_group: Mapped[int] = mapped_column(Integer, nullable=False)  # SymbolGroup enum value
    timeframe: Mapped[str] = mapped_column(String(10), nullable=False)
    regime_key: Mapped[str] = mapped_column(String(20), nullable=False)  # e.g., "UP_HIGH", "RANGE_LOW"

    # Значение порога
    threshold: Mapped[float] = mapped_column(Float, nullable=False)

    # Статистика для автоматической оптимизации
    total_decisions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    correct_decisions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    false_positives: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    false_negatives: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Последняя оптимизация
    last_optimized_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), onupdate=lambda: datetime.now(UTC).replace(tzinfo=None), nullable=False
    )


class NotificationSubscription(Base):
    """Подписка пользователя на уведомления."""

    __tablename__ = "notification_subscriptions"
    __table_args__ = (
        UniqueConstraint("user_id", "event_type", "channel", name="uq_notification_subscription"),
        Index("ix_notification_subscriptions_user_id", "user_id"),
        Index("ix_notification_subscriptions_active", "user_id", "event_type", "is_enabled"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)

    # Тип события
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)  # new_signal, signal_cancelled, signal_updated

    # Канал доставки
    channel: Mapped[str] = mapped_column(String(20), nullable=False)  # telegram, email

    # Статус подписки
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Лимит rate для этой подписки (может переопределять глобальный)
    rate_limit_per_minute: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Настройки подписки (фильтры, форматы и т.д.)
    preferences: Mapped[JsonObject] = mapped_column(JSON, default=dict, nullable=False)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
        nullable=False,
    )

    # Relationships
    user: Mapped[User] = relationship("User", back_populates="notification_subscriptions")
    notifications: Mapped[list["Notification"]] = relationship(
        "Notification", back_populates="subscription", cascade="all, delete-orphan"
    )


class Notification(Base):
    """Уведомление для доставки."""

    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_status_retry", "status", "next_retry_at"),
        Index("ix_notifications_subscription_id", "subscription_id"),
        Index("ix_notifications_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subscription_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("notification_subscriptions.id"), nullable=False
    )

    # Канал доставки (дублируется для быстрого доступа)
    channel: Mapped[str] = mapped_column(String(20), nullable=False)

    # Шаблон сообщения
    message_template: Mapped[str] = mapped_column(String(100), nullable=False)

    # Переменные для шаблона
    template_vars: Mapped[JsonObject] = mapped_column(JSON, nullable=False)

    # Статус доставки
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending"
    )  # pending, sent, failed, retrying

    # Количество попыток отправки
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Время следующей попытки (для retry)
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Время доставки
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Сообщение об ошибке (если доставка не удалась)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
        nullable=False,
    )

    # Relationship
    subscription: Mapped[NotificationSubscription] = relationship(
        "NotificationSubscription", back_populates="notifications"
    )


class ScheduledTask(Base):
    """Запланированная задача scheduler."""

    __tablename__ = "scheduled_tasks"
    __table_args__ = (
        UniqueConstraint("name", name="uq_scheduled_task_name"),
        Index("ix_scheduled_tasks_name", "name"),
        Index("ix_scheduled_tasks_next_run_at", "next_run_at"),
        Index("ix_scheduled_tasks_enabled", "enabled"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)

    # Интервал выполнения в секундах
    interval_seconds: Mapped[int] = mapped_column(Integer, nullable=False)

    # Приоритет задачи (1=CRITICAL, 2=HIGH, 3=NORMAL, 4=LOW)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=3)

    # Время последнего выполнения
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Время следующего выполнения
    next_run_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    # Счетчик успешных выполнений
    run_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Счетчик ошибок
    error_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Включена ли задача
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Дополнительная конфигурация (JSON)
    config: Mapped[JsonObject] = mapped_column(JSON, default=dict, nullable=False)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
        nullable=False,
    )

