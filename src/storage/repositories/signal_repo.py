"""
Репозиторий для работы с сигналами.
"""
from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import and_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.config import (
    Exchange,
    MarketType,
    RegimeTrend,
    RegimeVolatility,
    SignalDirection,
    SignalEventType,
)
from src.core.types import JsonArray, JsonObject
from src.storage.models import (
    BacktestRun,
    InstrumentsSnapshot,
    ModelVersion,
    Signal,
    SignalEvent,
)
from src.storage.retry import retry_db_operation


class SignalRepository:
    """
    Репозиторий для Signal, SignalEvent, ModelVersion, BacktestRun.
    
    Предоставляет CRUD операции для торговых сигналов, версий моделей,
    и результатов бэктестов. Все JSON поля типизированы через JsonObject/JsonArray.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ==================== Signal ====================

    async def get_active_signal(
        self,
        exchange: Exchange,
        market_type: MarketType,
        symbol: str,
        timeframe: str,
    ) -> Signal | None:
        """Получить активный сигнал для инструмента/TF."""
        stmt = (
            select(Signal)
            .where(
                Signal.exchange == exchange,
                Signal.market_type == market_type,
                Signal.symbol == symbol,
                Signal.timeframe == timeframe,
                Signal.is_active == True,
            )
            .options(selectinload(Signal.events))
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_all_active_signals(
        self,
        exchange: Exchange | None = None,
        market_type: MarketType | None = None,
    ) -> Sequence[Signal]:
        """Получить все активные сигналы."""
        stmt = select(Signal).where(Signal.is_active == True)

        if exchange:
            stmt = stmt.where(Signal.exchange == exchange)
        if market_type:
            stmt = stmt.where(Signal.market_type == market_type)

        stmt = stmt.order_by(Signal.created_at.desc())
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def create_signal(
        self,
        exchange: Exchange,
        market_type: MarketType,
        symbol: str,
        timeframe: str,
        direction: SignalDirection,
        entry_price: Decimal,
        entry_zone_low: Decimal,
        entry_zone_high: Decimal,
        stop_loss: Decimal,
        tp1: Decimal,
        tp2: Decimal,
        tp3: Decimal,
        risk_reward: float,
        confidence: float,
        regime_trend: RegimeTrend,
        regime_volatility: RegimeVolatility,
        reason: list[str],
        model_version: str,
        features_snapshot: JsonObject | None = None,
    ) -> Signal:
        """Создать новый сигнал."""
        # Деактивируем старый сигнал если есть
        old_signal = await self.get_active_signal(exchange, market_type, symbol, timeframe)
        if old_signal:
            old_signal.is_active = False
            # Добавляем событие отмены
            cancel_event = SignalEvent(
                signal_id=old_signal.id,
                event_type=SignalEventType.CANCELLED,
                reason="Replaced by new signal",
            )
            self.session.add(cancel_event)

        signal = Signal(
            exchange=exchange,
            market_type=market_type,
            symbol=symbol,
            timeframe=timeframe,
            direction=direction,
            entry_price=entry_price,
            entry_zone_low=entry_zone_low,
            entry_zone_high=entry_zone_high,
            stop_loss=stop_loss,
            tp1=tp1,
            tp2=tp2,
            tp3=tp3,
            risk_reward=risk_reward,
            confidence=confidence,
            regime_trend=regime_trend,
            regime_volatility=regime_volatility,
            reason=reason,
            model_version=model_version,
            features_snapshot=features_snapshot,
        )
        self.session.add(signal)
        await self.session.flush()

        # Добавляем событие NEW
        new_event = SignalEvent(
            signal_id=signal.id,
            event_type=SignalEventType.NEW,
        )
        self.session.add(new_event)

        return signal

    async def create_or_update_signal(
        self,
        exchange: Exchange,
        market_type: MarketType,
        symbol: str,
        timeframe: str,
        direction: SignalDirection,
        entry_price: Decimal,
        entry_zone_low: Decimal,
        entry_zone_high: Decimal,
        stop_loss: Decimal,
        tp1: Decimal,
        tp2: Decimal,
        tp3: Decimal,
        risk_reward: float,
        confidence: float,
        regime_trend: RegimeTrend,
        regime_volatility: RegimeVolatility,
        reason: list[str],
        model_version: str,
        features_snapshot: JsonObject | None = None,
    ) -> Signal:
        """
        Создать или обновить сигнал (deduplication для ручных сканов).
        
        Args:
            (same as create_signal)
            
        Returns:
            Signal (existing or newly created)
        """
        # Проверяем, есть ли уже активный сигнал для этого инструмента/TF
        existing = await self.get_active_signal(exchange, market_type, symbol, timeframe)
        
        if existing:
            # Обновляем существующий (если параметры изменились)
            existing.direction = direction
            existing.entry_price = entry_price
            existing.entry_zone_low = entry_zone_low
            existing.entry_zone_high = entry_zone_high
            existing.stop_loss = stop_loss
            existing.tp1 = tp1
            existing.tp2 = tp2
            existing.tp3 = tp3
            existing.risk_reward = risk_reward
            existing.confidence = confidence
            existing.regime_trend = regime_trend
            existing.regime_volatility = regime_volatility
            existing.reason = reason
            existing.model_version = model_version
            existing.features_snapshot = features_snapshot
            
            # Добавляем событие UPDATED
            update_event = SignalEvent(
                signal_id=existing.id,
                event_type=SignalEventType.UPDATED,
                reason="Manual scan update",
            )
            self.session.add(update_event)
            
            return existing
        else:
            # Создаём новый
            return await self.create_signal(
                exchange=exchange,
                market_type=market_type,
                symbol=symbol,
                timeframe=timeframe,
                direction=direction,
                entry_price=entry_price,
                entry_zone_low=entry_zone_low,
                entry_zone_high=entry_zone_high,
                stop_loss=stop_loss,
                tp1=tp1,
                tp2=tp2,
                tp3=tp3,
                risk_reward=risk_reward,
                confidence=confidence,
                regime_trend=regime_trend,
                regime_volatility=regime_volatility,
                reason=reason,
                model_version=model_version,
                features_snapshot=features_snapshot,
            )

    async def update_signal(
        self,
        signal_id: int,
        stop_loss: Decimal | None = None,
        tp1: Decimal | None = None,
        tp2: Decimal | None = None,
        tp3: Decimal | None = None,
        risk_reward: float | None = None,
        reason: str | None = None,
    ) -> Signal | None:
        """Обновить параметры сигнала."""
        stmt = select(Signal).where(Signal.id == signal_id)
        result = await self.session.execute(stmt)
        signal = result.scalar_one_or_none()

        if not signal:
            return None

        if stop_loss is not None:
            signal.stop_loss = stop_loss
        if tp1 is not None:
            signal.tp1 = tp1
        if tp2 is not None:
            signal.tp2 = tp2
        if tp3 is not None:
            signal.tp3 = tp3
        if risk_reward is not None:
            signal.risk_reward = risk_reward

        # Добавляем событие UPDATED
        update_event = SignalEvent(
            signal_id=signal.id,
            event_type=SignalEventType.UPDATED,
            reason=reason,
        )
        self.session.add(update_event)

        return signal

    async def cancel_signal(
        self,
        signal_id: int,
        reason: str = "Conditions invalidated",
    ) -> bool:
        """Отменить сигнал."""
        stmt = select(Signal).where(Signal.id == signal_id)
        result = await self.session.execute(stmt)
        signal = result.scalar_one_or_none()

        if not signal:
            return False

        signal.is_active = False

        # Добавляем событие CANCELLED
        cancel_event = SignalEvent(
            signal_id=signal.id,
            event_type=SignalEventType.CANCELLED,
            reason=reason,
        )
        self.session.add(cancel_event)

        return True

    async def get_signals_history(
        self,
        exchange: Exchange | None = None,
        market_type: MarketType | None = None,
        symbol: str | None = None,
        timeframe: str | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 100,
    ) -> Sequence[Signal]:
        """Получить историю сигналов."""
        stmt = select(Signal).options(selectinload(Signal.events))

        if exchange:
            stmt = stmt.where(Signal.exchange == exchange)
        if market_type:
            stmt = stmt.where(Signal.market_type == market_type)
        if symbol:
            stmt = stmt.where(Signal.symbol == symbol)
        if timeframe:
            stmt = stmt.where(Signal.timeframe == timeframe)
        if start:
            # Убираем timezone если есть (для TIMESTAMP WITHOUT TIME ZONE)
            start_naive = start.replace(tzinfo=None) if start.tzinfo else start
            stmt = stmt.where(Signal.created_at >= start_naive)
        if end:
            # Убираем timezone если есть (для TIMESTAMP WITHOUT TIME ZONE)
            end_naive = end.replace(tzinfo=None) if end.tzinfo else end
            stmt = stmt.where(Signal.created_at <= end_naive)

        stmt = stmt.order_by(Signal.created_at.desc()).limit(limit)
        result = await self.session.execute(stmt)
        return result.scalars().all()

    @retry_db_operation()
    async def get_signals_for_outcome_check(
        self,
        min_age_minutes: int = 60,
        limit: int = 50,
    ) -> Sequence[Signal]:
        """
        Получить сигналы для проверки исхода.
        
        Args:
            min_age_minutes: минимальный возраст сигнала в минутах
            limit: максимальное количество
            
        Returns:
            Список сигналов без заполненного outcome
        """
        cutoff_time = datetime.now(UTC) - timedelta(minutes=min_age_minutes)
        # Убираем timezone для PostgreSQL TIMESTAMP WITHOUT TIME ZONE
        cutoff_time = cutoff_time.replace(tzinfo=None)

        stmt = (
            select(Signal)
            .where(
                and_(
                    Signal.created_at <= cutoff_time,
                    Signal.outcome.is_(None),  # outcome еще не проставлен
                )
            )
            .order_by(Signal.created_at.asc())  # проверяем сначала старые
            .limit(limit)
        )

        result = await self.session.execute(stmt)
        return result.scalars().all()

    @retry_db_operation()
    async def update_signal_outcome(
        self,
        signal_id: int,
        outcome: str,
        actual_pnl_pct: float | None = None,
        exit_price: Decimal | None = None,
        exit_time: datetime | None = None,
    ) -> bool:
        """
        Обновить исход сигнала.
        
        Args:
            signal_id: ID сигнала
            outcome: "tp", "sl", или "expired"
            actual_pnl_pct: фактический P&L в процентах
            exit_price: цена выхода
            exit_time: время выхода
            
        Returns:
            True если обновлено успешно
        """
        stmt = (
            update(Signal)
            .where(Signal.id == signal_id)
            .values(
                outcome=outcome,
                actual_pnl_pct=actual_pnl_pct,
                exit_price=exit_price,
                exit_time=exit_time,
            )
        )

        result = await self.session.execute(stmt)
        return result.rowcount > 0

    # ==================== ModelVersion ====================

    async def get_active_model(self) -> ModelVersion | None:
        """Получить активную модель."""
        stmt = select(ModelVersion).where(ModelVersion.is_active == True)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create_model_version(
        self,
        version: str,
        model_type: str,
        artifact_path: str,
        metrics: JsonObject,
        train_params: JsonObject | None = None,
        train_start: datetime | None = None,
        train_end: datetime | None = None,
        set_active: bool = False,
    ) -> ModelVersion:
        """Создать новую версию модели."""
        if set_active:
            # Деактивируем текущую активную
            await self.session.execute(
                update(ModelVersion).where(ModelVersion.is_active == True).values(is_active=False)
            )

        model = ModelVersion(
            version=version,
            model_type=model_type,
            artifact_path=artifact_path,
            metrics=metrics,
            train_params=train_params,
            train_start=train_start,
            train_end=train_end,
            is_active=set_active,
        )
        self.session.add(model)
        await self.session.flush()
        return model

    # ==================== InstrumentsSnapshot ====================

    async def get_instruments_snapshot(
        self,
        exchange: Exchange,
        market_type: MarketType,
        mode: str,
    ) -> InstrumentsSnapshot | None:
        """Получить последний снимок инструментов."""
        from src.config import SelectionMode

        stmt = (
            select(InstrumentsSnapshot)
            .where(
                InstrumentsSnapshot.exchange == exchange,
                InstrumentsSnapshot.market_type == market_type,
                InstrumentsSnapshot.mode == SelectionMode(mode),
            )
            .order_by(InstrumentsSnapshot.computed_at.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def save_instruments_snapshot(
        self,
        exchange: Exchange,
        market_type: MarketType,
        mode: str,
        ranked_symbols: JsonArray,
    ) -> InstrumentsSnapshot:
        """Сохранить снимок инструментов."""
        from src.config import SelectionMode

        snapshot = InstrumentsSnapshot(
            exchange=exchange,
            market_type=market_type,
            mode=SelectionMode(mode),
            ranked_symbols=ranked_symbols,
        )
        self.session.add(snapshot)
        await self.session.flush()
        return snapshot

    # ==================== BacktestRun ====================

    async def create_backtest_run(
        self,
        exchange: Exchange,
        market_type: MarketType,
        start_date: datetime,
        end_date: datetime,
        k_sl: float,
        k_tp: float,
        total_signals: int,
        win_count: int,
        loss_count: int,
        hold_count: int,
        winrate: float,
        expectancy: float,
        avg_rr: float,
        max_drawdown: float,
        symbol: str | None = None,
        timeframe: str | None = None,
        model_version: str | None = None,
        profit_factor: float | None = None,
        metrics_by_timeframe: JsonObject | None = None,
        metrics_by_regime: JsonObject | None = None,
        confidence_vs_outcome: JsonObject | None = None,
    ) -> BacktestRun:
        """Создать запись о бэктесте."""
        run = BacktestRun(
            exchange=exchange,
            market_type=market_type,
            symbol=symbol,
            timeframe=timeframe,
            start_date=start_date,
            end_date=end_date,
            k_sl=k_sl,
            k_tp=k_tp,
            model_version=model_version,
            total_signals=total_signals,
            win_count=win_count,
            loss_count=loss_count,
            hold_count=hold_count,
            winrate=winrate,
            expectancy=expectancy,
            avg_rr=avg_rr,
            max_drawdown=max_drawdown,
            profit_factor=profit_factor,
            metrics_by_timeframe=metrics_by_timeframe,
            metrics_by_regime=metrics_by_regime,
            confidence_vs_outcome=confidence_vs_outcome,
        )
        self.session.add(run)
        await self.session.flush()
        return run

