"""
DEPRECATED: Репозиторий для работы со свечами.

Этот репозиторий больше не используется (forbid_market_data_cache).
Рыночные данные (свечи, OI, funding rate) получаются напрямую из API биржи.
Таблицы удалены миграцией 20260103_drop_market_cache.
"""
from __future__ import annotations

import warnings
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import Exchange, MarketType
from src.storage.models import Candle, DerivativesMetrics


class CandleRepository:
    """
    DEPRECATED: Репозиторий для Candle и DerivativesMetrics.
    
    Не используется — таблицы удалены. Оставлен для совместимости,
    но все методы вызовут DeprecationWarning.
    """
    
    def __init__(self, session: AsyncSession) -> None:
        warnings.warn(
            "CandleRepository is deprecated. Market data should be fetched directly from exchange APIs.",
            DeprecationWarning,
            stacklevel=2,
        )
        self.session = session

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ==================== Candles ====================

    async def get_candles(
        self,
        exchange: Exchange,
        market_type: MarketType,
        symbol: str,
        timeframe: str,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int | None = None,
    ) -> Sequence[Candle]:
        """Получить свечи с фильтрацией."""
        stmt = (
            select(Candle)
            .where(
                Candle.exchange == exchange,
                Candle.market_type == market_type,
                Candle.symbol == symbol,
                Candle.timeframe == timeframe,
            )
            .order_by(Candle.timestamp.asc())
        )

        if start:
            stmt = stmt.where(Candle.timestamp >= start)
        if end:
            stmt = stmt.where(Candle.timestamp <= end)
        if limit:
            stmt = stmt.limit(limit)

        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def get_latest_candle(
        self,
        exchange: Exchange,
        market_type: MarketType,
        symbol: str,
        timeframe: str,
    ) -> Candle | None:
        """Получить последнюю свечу."""
        stmt = (
            select(Candle)
            .where(
                Candle.exchange == exchange,
                Candle.market_type == market_type,
                Candle.symbol == symbol,
                Candle.timeframe == timeframe,
            )
            .order_by(Candle.timestamp.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def upsert_candles(
        self,
        candles: list[dict],
    ) -> int:
        """
        Вставить или обновить свечи (bulk upsert).

        Args:
            candles: список словарей с полями:
                exchange, market_type, symbol, timeframe, timestamp,
                open, high, low, close, volume

        Returns:
            количество обработанных записей
        """
        if not candles:
            return 0

        stmt = insert(Candle).values(candles)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_candle",
            set_={
                "open": stmt.excluded.open,
                "high": stmt.excluded.high,
                "low": stmt.excluded.low,
                "close": stmt.excluded.close,
                "volume": stmt.excluded.volume,
            },
        )
        await self.session.execute(stmt)
        return len(candles)

    async def delete_old_candles(
        self,
        exchange: Exchange,
        market_type: MarketType,
        symbol: str,
        timeframe: str,
        before: datetime,
    ) -> int:
        """Удалить старые свечи."""
        stmt = (
            delete(Candle)
            .where(
                Candle.exchange == exchange,
                Candle.market_type == market_type,
                Candle.symbol == symbol,
                Candle.timeframe == timeframe,
                Candle.timestamp < before,
            )
            .returning(Candle.id)
        )
        result = await self.session.execute(stmt)
        return len(result.all())

    # ==================== DerivativesMetrics ====================

    async def get_derivatives_metrics(
        self,
        exchange: Exchange,
        symbol: str,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int | None = None,
    ) -> Sequence[DerivativesMetrics]:
        """Получить метрики деривативов."""
        stmt = (
            select(DerivativesMetrics)
            .where(
                DerivativesMetrics.exchange == exchange,
                DerivativesMetrics.symbol == symbol,
            )
            .order_by(DerivativesMetrics.timestamp.asc())
        )

        if start:
            stmt = stmt.where(DerivativesMetrics.timestamp >= start)
        if end:
            stmt = stmt.where(DerivativesMetrics.timestamp <= end)
        if limit:
            stmt = stmt.limit(limit)

        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def upsert_derivatives_metrics(
        self,
        metrics: list[dict],
    ) -> int:
        """
        Вставить или обновить метрики деривативов.

        Args:
            metrics: список словарей с полями:
                exchange, symbol, timestamp, open_interest, funding_rate

        Returns:
            количество обработанных записей
        """
        if not metrics:
            return 0

        stmt = insert(DerivativesMetrics).values(metrics)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_derivatives_metrics",
            set_={
                "open_interest": stmt.excluded.open_interest,
                "funding_rate": stmt.excluded.funding_rate,
            },
        )
        await self.session.execute(stmt)
        return len(metrics)

    async def get_latest_oi(
        self,
        exchange: Exchange,
        symbol: str,
    ) -> Decimal | None:
        """Получить последний Open Interest."""
        stmt = (
            select(DerivativesMetrics.open_interest)
            .where(
                DerivativesMetrics.exchange == exchange,
                DerivativesMetrics.symbol == symbol,
                DerivativesMetrics.open_interest.isnot(None),
            )
            .order_by(DerivativesMetrics.timestamp.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_latest_funding(
        self,
        exchange: Exchange,
        symbol: str,
    ) -> Decimal | None:
        """Получить последний Funding Rate."""
        stmt = (
            select(DerivativesMetrics.funding_rate)
            .where(
                DerivativesMetrics.exchange == exchange,
                DerivativesMetrics.symbol == symbol,
                DerivativesMetrics.funding_rate.isnot(None),
            )
            .order_by(DerivativesMetrics.timestamp.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

