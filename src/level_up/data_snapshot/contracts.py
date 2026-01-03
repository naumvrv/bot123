"""
Data Snapshot контракты.

MarketSnapshot — единый объект "срез рынка" на момент времени.
Все решения принимаются только на этом снапшоте,
никаких "догоняющих" пересчётов.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, UTC
from decimal import Decimal
from typing import TYPE_CHECKING

import pandas as pd

if TYPE_CHECKING:
    from src.analysis.contracts import RegimeSnapshot
    from src.strategy.ml_engine import FeaturesSnapshot
    from src.config import Exchange, MarketType


@dataclass(frozen=True)
class MarketSnapshot:
    """
    Единый срез рынка на момент времени.
    
    Собирается один раз и используется всеми downstream компонентами:
    - MarketRegimeGate
    - WhaleContext (когда будет реализован)
    - SignalModel
    - RiskEngine
    - MetaControl
    
    Immutable (frozen=True) — после создания не меняется.
    """
    
    # Идентификация
    symbol: str
    exchange: "Exchange"
    market_type: "MarketType"
    timeframe: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
    
    # OHLCV данные (основной источник)
    ohlcv_df: pd.DataFrame = field(default_factory=pd.DataFrame)
    
    # Regime (факты о состоянии рынка)
    regime_snapshot: "RegimeSnapshot | None" = None
    
    # Features для ML (если построены)
    features_snapshot: "FeaturesSnapshot | None" = None
    
    # Дополнительные биржевые метрики (если доступны)
    funding_rate_last: Decimal | None = None
    open_interest_last: Decimal | None = None
    
    # Метаданные сбора
    data_source: str = "collector"
    collection_latency_ms: float = 0.0
    
    def __post_init__(self) -> None:
        """Валидация после создания."""
        # frozen=True не позволяет менять поля, но __post_init__ вызывается до заморозки
        if self.ohlcv_df is not None and not isinstance(self.ohlcv_df, pd.DataFrame):
            raise TypeError("ohlcv_df must be a pandas DataFrame")
    
    @property
    def has_regime(self) -> bool:
        """Проверить, есть ли данные о режиме."""
        return self.regime_snapshot is not None
    
    @property
    def has_features(self) -> bool:
        """Проверить, есть ли features для ML."""
        return self.features_snapshot is not None
    
    @property
    def has_futures_data(self) -> bool:
        """Проверить, есть ли данные фьючерсов (OI/Funding)."""
        return self.funding_rate_last is not None or self.open_interest_last is not None
    
    @property
    def ohlcv_rows(self) -> int:
        """Количество свечей в OHLCV."""
        return len(self.ohlcv_df) if self.ohlcv_df is not None else 0
    
    @property
    def last_close(self) -> Decimal | None:
        """Последняя цена закрытия."""
        if self.ohlcv_df is not None and len(self.ohlcv_df) > 0:
            return Decimal(str(self.ohlcv_df["close"].iloc[-1]))
        return None
    
    def to_dict(self) -> dict:
        """Преобразовать в словарь (без DataFrame)."""
        return {
            "symbol": self.symbol,
            "exchange": self.exchange.value if hasattr(self.exchange, "value") else str(self.exchange),
            "market_type": self.market_type.value if hasattr(self.market_type, "value") else str(self.market_type),
            "timeframe": self.timeframe,
            "timestamp": self.timestamp.isoformat(),
            "ohlcv_rows": self.ohlcv_rows,
            "has_regime": self.has_regime,
            "has_features": self.has_features,
            "funding_rate_last": str(self.funding_rate_last) if self.funding_rate_last else None,
            "open_interest_last": str(self.open_interest_last) if self.open_interest_last else None,
            "data_source": self.data_source,
            "collection_latency_ms": self.collection_latency_ms,
        }

