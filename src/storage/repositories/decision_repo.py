"""
Репозиторий для работы с логами решений модели.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import (
    RegimeTrend,
    RegimeVolatility,
    get_logger,
)
from src.storage.models import ModelDecision, ThresholdConfig

logger = get_logger(__name__)


class DecisionRepository:
    """Репозиторий для ModelDecision."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, decision: ModelDecision) -> ModelDecision:
        """Создать запись о решении модели."""
        self.session.add(decision)
        await self.session.flush()
        return decision

    async def update_outcome(
        self,
        decision_id: int,
        actual_outcome: str,
        outcome_pnl: float | None,
        outcome_timestamp: datetime,
        error_type: str,
        mfe: float | None = None,
        mae: float | None = None,
    ) -> None:
        """Обновить результат решения после истечения horizon."""
        decision = await self.session.get(ModelDecision, decision_id)
        if decision:
            decision.actual_outcome = actual_outcome
            decision.outcome_pnl = outcome_pnl
            decision.outcome_timestamp = outcome_timestamp
            decision.error_type = error_type
            decision.max_favorable_excursion = mfe
            decision.max_adverse_excursion = mae
            await self.session.flush()

    async def get_pending_outcomes(
        self,
        before_timestamp: datetime,
    ) -> list[ModelDecision]:
        """Получить решения, ожидающие результата."""
        stmt = select(ModelDecision).where(
            and_(
                ModelDecision.actual_outcome.is_(None),
                ModelDecision.timestamp < before_timestamp,
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_error_stats(
        self,
        symbol: str | None = None,
        timeframe: str | None = None,
        regime_trend: RegimeTrend | None = None,
        regime_volatility: RegimeVolatility | None = None,
        days: int = 30,
    ) -> dict[str, Any]:
        """
        Получить статистику ошибок модели.

        Returns:
            {
                "total": int,
                "correct": int,
                "false_positives": int,
                "false_negatives": int,
                "error_rate": float,
                "accuracy": float,
            }
        """
        since = datetime.now(UTC) - timedelta(days=days)

        conditions = [
            ModelDecision.actual_outcome.isnot(None),
            ModelDecision.timestamp >= since,
        ]

        if symbol:
            conditions.append(ModelDecision.symbol == symbol)
        if timeframe:
            conditions.append(ModelDecision.timeframe == timeframe)
        if regime_trend:
            conditions.append(ModelDecision.regime_trend == regime_trend)
        if regime_volatility:
            conditions.append(ModelDecision.regime_volatility == regime_volatility)

        # Подсчёт по типам ошибок
        stmt = select(
            ModelDecision.error_type,
            func.count(ModelDecision.id).label("count"),
        ).where(and_(*conditions)).group_by(ModelDecision.error_type)

        result = await self.session.execute(stmt)
        counts = {row.error_type: row.count for row in result}

        total = sum(counts.values())
        correct = counts.get("correct", 0)
        false_positives = counts.get("false_positive", 0)
        false_negatives = counts.get("false_negative", 0)

        return {
            "total": total,
            "correct": correct,
            "false_positives": false_positives,
            "false_negatives": false_negatives,
            "error_rate": (false_positives + false_negatives) / total if total > 0 else 0.0,
            "accuracy": correct / total if total > 0 else 0.0,
        }

    async def get_confidence_accuracy(
        self,
        bins: list[float] | None = None,
        days: int = 30,
    ) -> dict[str, dict[str, float]]:
        """
        Получить accuracy по бинам confidence.

        Returns:
            {
                "0.5-0.6": {"count": 100, "accuracy": 0.55},
                "0.6-0.7": {"count": 150, "accuracy": 0.62},
                ...
            }
        """
        if bins is None:
            bins = [0.5, 0.6, 0.7, 0.8, 0.9, 1.0]

        since = datetime.now(UTC) - timedelta(days=days)

        results = {}
        for i in range(len(bins) - 1):
            low, high = bins[i], bins[i + 1]
            bin_name = f"{low:.1f}-{high:.1f}"

            stmt = select(
                func.count(ModelDecision.id).label("total"),
                func.sum(
                    func.cast(ModelDecision.error_type == "correct", Integer)
                ).label("correct"),
            ).where(
                and_(
                    ModelDecision.actual_outcome.isnot(None),
                    ModelDecision.timestamp >= since,
                    ModelDecision.confidence >= low,
                    ModelDecision.confidence < high,
                )
            )

            result = await self.session.execute(stmt)
            row = result.one()

            total = row.total or 0
            correct = row.correct or 0

            results[bin_name] = {
                "count": total,
                "accuracy": correct / total if total > 0 else 0.0,
            }

        return results

    async def get_recent_decisions(
        self,
        symbol: str | None = None,
        timeframe: str | None = None,
        limit: int = 100,
    ) -> list[ModelDecision]:
        """Получить последние решения."""
        conditions = []
        if symbol:
            conditions.append(ModelDecision.symbol == symbol)
        if timeframe:
            conditions.append(ModelDecision.timeframe == timeframe)

        stmt = select(ModelDecision)
        if conditions:
            stmt = stmt.where(and_(*conditions))
        stmt = stmt.order_by(ModelDecision.timestamp.desc()).limit(limit)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())


class ThresholdConfigRepository:
    """Репозиторий для ThresholdConfig."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_threshold(
        self,
        symbol_group: int,
        timeframe: str,
        regime_key: str,
    ) -> float | None:
        """Получить настроенный порог."""
        stmt = select(ThresholdConfig.threshold).where(
            and_(
                ThresholdConfig.symbol_group == symbol_group,
                ThresholdConfig.timeframe == timeframe,
                ThresholdConfig.regime_key == regime_key,
            )
        )
        result = await self.session.execute(stmt)
        row = result.scalar_one_or_none()
        return row

    async def upsert_threshold(
        self,
        symbol_group: int,
        timeframe: str,
        regime_key: str,
        threshold: float,
    ) -> ThresholdConfig:
        """Создать или обновить порог."""
        stmt = select(ThresholdConfig).where(
            and_(
                ThresholdConfig.symbol_group == symbol_group,
                ThresholdConfig.timeframe == timeframe,
                ThresholdConfig.regime_key == regime_key,
            )
        )
        result = await self.session.execute(stmt)
        config = result.scalar_one_or_none()

        if config:
            config.threshold = threshold
            config.updated_at = datetime.now(UTC).replace(tzinfo=None)
        else:
            config = ThresholdConfig(
                symbol_group=symbol_group,
                timeframe=timeframe,
                regime_key=regime_key,
                threshold=threshold,
            )
            self.session.add(config)

        await self.session.flush()
        return config

    async def update_stats(
        self,
        symbol_group: int,
        timeframe: str,
        regime_key: str,
        is_correct: bool,
        is_false_positive: bool = False,
        is_false_negative: bool = False,
    ) -> None:
        """Обновить статистику для автоматической оптимизации."""
        stmt = select(ThresholdConfig).where(
            and_(
                ThresholdConfig.symbol_group == symbol_group,
                ThresholdConfig.timeframe == timeframe,
                ThresholdConfig.regime_key == regime_key,
            )
        )
        result = await self.session.execute(stmt)
        config = result.scalar_one_or_none()

        if config:
            config.total_decisions += 1
            if is_correct:
                config.correct_decisions += 1
            if is_false_positive:
                config.false_positives += 1
            if is_false_negative:
                config.false_negatives += 1
            await self.session.flush()

    async def get_all_configs(self) -> list[ThresholdConfig]:
        """Получить все конфигурации порогов."""
        stmt = select(ThresholdConfig)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())


# Импорт Integer для использования в func.cast
from sqlalchemy import Integer


