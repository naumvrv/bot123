"""
Сканер рынка для генерации сигналов.
"""
from __future__ import annotations

import asyncio

import pandas as pd

from src.config import (
    Exchange,
    IndicatorConfig,
    MarketType,
    SelectionMode,
    SignalEventType,
    get_logger,
)
from src.data.collectors import get_collector, get_ranked_instruments
from src.signals.generator import SignalCandidate, SignalGenerator
from src.signals.validator import SignalValidator
from src.signals.validator.signal_validator import SignalLifecycleManager
from src.storage import UserRepository, get_async_session
from src.strategy.ml_engine import FeatureBuilder, MLModel

logger = get_logger(__name__)


class MarketScanner:
    """Сканер рынков для генерации сигналов."""

    def __init__(
        self,
        model: MLModel,
    ) -> None:
        self.model = model
        self.feature_builder = FeatureBuilder()
        self.lifecycle_manager = SignalLifecycleManager()

    async def scan_timeframe(
        self,
        exchange: Exchange,
        market_type: MarketType,
        timeframe: str,
        symbols: list[str],
        validator: SignalValidator,
    ) -> list[tuple[SignalEventType, SignalCandidate]]:
        """
        Сканировать один таймфрейм.

        Args:
            exchange: биржа
            market_type: тип рынка
            timeframe: таймфрейм
            symbols: список символов
            validator: валидатор

        Returns:
            список (event_type, signal) для уведомления
        """
        collector = get_collector(exchange)
        generator = SignalGenerator(self.model)
        results = []

        for symbol in symbols:
            try:
                # Получаем данные
                candles = await collector.fetch_ohlcv(
                    symbol=symbol,
                    timeframe=timeframe,
                    market_type=market_type,
                    limit=IndicatorConfig.EMA_SLOW + 50,  # Достаточно для всех индикаторов
                )

                if len(candles) < IndicatorConfig.EMA_SLOW + 10:
                    continue

                # Преобразуем в DataFrame
                df = pd.DataFrame([
                    {
                        "timestamp": c.timestamp,
                        "open": float(c.open),
                        "high": float(c.high),
                        "low": float(c.low),
                        "close": float(c.close),
                        "volume": float(c.volume),
                    }
                    for c in candles
                ])

                # Строим фичи
                features = self.feature_builder.build_snapshot(df, symbol, timeframe)
                if features is None:
                    continue

                # Генерируем сигнал
                candidate = generator.generate(
                    df=df,
                    features=features,
                    symbol=symbol,
                    exchange=exchange,
                    market_type=market_type,
                    timeframe=timeframe,
                )

                if candidate is None:
                    continue

                # Обрабатываем через lifecycle manager
                event_type, signal, reason = self.lifecycle_manager.process_candidate(
                    candidate, validator
                )

                if event_type and signal:
                    results.append((event_type, signal))

            except Exception as e:
                logger.error(f"Error scanning {symbol} {timeframe}: {e}")
                continue

            # Rate limiting между символами
            await asyncio.sleep(0.1)

        return results

    async def full_scan(
        self,
        exchange: Exchange,
        market_type: MarketType,
        mode: SelectionMode,
        timeframes: list[str],
        top_n: int,
        validator: SignalValidator,
    ) -> list[tuple[SignalEventType, SignalCandidate]]:
        """
        Полный скан рынка.

        Args:
            exchange: биржа
            market_type: тип рынка
            mode: режим отбора инструментов
            timeframes: список таймфреймов
            top_n: количество инструментов
            validator: валидатор

        Returns:
            список (event_type, signal)
        """
        # Получаем список инструментов
        instruments = await get_ranked_instruments(exchange, market_type, mode, top_n)
        symbols = [i.symbol for i in instruments]

        logger.info(f"Scanning {len(symbols)} symbols on {len(timeframes)} timeframes")

        all_results = []

        for tf in timeframes:
            results = await self.scan_timeframe(
                exchange=exchange,
                market_type=market_type,
                timeframe=tf,
                symbols=symbols,
                validator=validator,
            )
            all_results.extend(results)

        logger.info(f"Scan complete: {len(all_results)} signals generated")
        return all_results


async def run_scan_for_user(
    scanner: MarketScanner,
    user_id: int,
) -> list[tuple[SignalEventType, SignalCandidate]]:
    """
    Запустить скан для конкретного пользователя.

    Args:
        scanner: сканер
        user_id: ID пользователя

    Returns:
        список сигналов
    """
    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(user_id)

        if not user or not user.settings:
            return []

        settings = user.settings

        validator = SignalValidator(
            confidence_threshold=settings.confidence_threshold,
            min_rr=settings.min_rr,
            regime_filter_enabled=settings.regime_filter_enabled,
        )

        results = await scanner.full_scan(
            exchange=settings.exchange,
            market_type=settings.market_type,
            mode=settings.selection_mode,
            timeframes=settings.timeframes,
            top_n=settings.top_n,
            validator=validator,
        )

        return results

