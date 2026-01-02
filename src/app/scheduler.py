"""
Планировщик задач 24/7.

Включает:
- Периодическое сканирование рынков
- Автоматический retrain модели
- Валидация performance
"""
from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from datetime import UTC, datetime
from typing import Any

from src.config import TimeframeConfig, get_logger, get_settings

logger = get_logger(__name__)


class AsyncScheduler:
    """Асинхронный планировщик задач."""

    def __init__(self) -> None:
        self._tasks: dict[str, asyncio.Task] = {}
        self._running = False

    async def start(self) -> None:
        """Запустить планировщик."""
        self._running = True
        logger.info("Scheduler started")

    async def stop(self) -> None:
        """Остановить планировщик."""
        self._running = False

        for name, task in self._tasks.items():
            if not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

        self._tasks.clear()
        logger.info("Scheduler stopped")

    def schedule_interval(
        self,
        name: str,
        coro_func: Callable[[], Coroutine[Any, Any, None]],
        interval_seconds: int,
        run_immediately: bool = True,
    ) -> None:
        """
        Запланировать задачу с интервалом.

        Args:
            name: имя задачи
            coro_func: async функция для выполнения
            interval_seconds: интервал в секундах
            run_immediately: запустить сразу или через интервал
        """
        if name in self._tasks:
            logger.warning(f"Task {name} already scheduled, skipping")
            return

        async def _runner():
            if not run_immediately:
                await asyncio.sleep(interval_seconds)

            while self._running:
                try:
                    await coro_func()
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    logger.error(f"Error in task {name}: {e}")

                await asyncio.sleep(interval_seconds)

        task = asyncio.create_task(_runner())
        self._tasks[name] = task
        logger.info(f"Scheduled task {name} every {interval_seconds}s")

    def cancel_task(self, name: str) -> bool:
        """Отменить задачу."""
        if name in self._tasks:
            self._tasks[name].cancel()
            del self._tasks[name]
            return True
        return False


class ScanScheduler:
    """Планировщик сканирования рынков."""

    def __init__(
        self,
        scan_callback: Callable[[str], Coroutine[Any, Any, None]],
        frequency_profile: str = "moderate",
    ) -> None:
        """
        Args:
            scan_callback: async функция сканирования (принимает timeframe)
            frequency_profile: профиль частоты (rare/moderate/frequent)
        """
        self.scan_callback = scan_callback
        self.frequency_profile = frequency_profile
        self._scheduler = AsyncScheduler()

    async def start(self, timeframes: list[str]) -> None:
        """Запустить планировщик для указанных таймфреймов."""
        await self._scheduler.start()

        for tf in timeframes:
            interval = TimeframeConfig.get_scan_interval(tf, self.frequency_profile)

            async def _scan(timeframe=tf):
                await self.scan_callback(timeframe)

            self._scheduler.schedule_interval(
                name=f"scan_{tf}",
                coro_func=_scan,
                interval_seconds=interval,
                run_immediately=False,  # Ждём первый интервал
            )

    async def stop(self) -> None:
        """Остановить планировщик."""
        await self._scheduler.stop()

    def update_frequency(self, frequency_profile: str) -> None:
        """Обновить профиль частоты (потребуется перезапуск)."""
        self.frequency_profile = frequency_profile


class AutoRetrainScheduler:
    """
    Планировщик автоматического переобучения модели.
    
    Функции:
    - Еженедельный retrain
    - Валидация performance каждые N часов
    - Уведомления о drift
    """

    def __init__(
        self,
        retrain_callback: Callable[[], Coroutine[Any, Any, None]] | None = None,
        validation_callback: Callable[[], Coroutine[Any, Any, None]] | None = None,
        admin_notify_callback: Callable[[str], Coroutine[Any, Any, None]] | None = None,
    ) -> None:
        self.retrain_callback = retrain_callback
        self.validation_callback = validation_callback
        self.admin_notify_callback = admin_notify_callback

        self._scheduler = AsyncScheduler()
        self._last_retrain: datetime | None = None
        self._retrain_count = 0

    async def start(
        self,
        retrain_day: int = 6,  # 0=Mon, 6=Sun
        retrain_hour: int = 3,
        validation_interval_hours: int = 6,
    ) -> None:
        """
        Запустить планировщик.
        
        Args:
            retrain_day: день недели для retrain (0-6)
            retrain_hour: час для retrain
            validation_interval_hours: интервал валидации в часах
        """
        await self._scheduler.start()

        # Планируем еженедельный retrain
        self._scheduler.schedule_interval(
            name="weekly_retrain",
            coro_func=lambda: self._check_and_retrain(retrain_day, retrain_hour),
            interval_seconds=3600,  # Проверяем каждый час
            run_immediately=False,
        )

        # Планируем валидацию
        if self.validation_callback:
            self._scheduler.schedule_interval(
                name="model_validation",
                coro_func=self._validate_model,
                interval_seconds=validation_interval_hours * 3600,
                run_immediately=False,
            )

        logger.info(f"Auto-retrain scheduler started (day={retrain_day}, hour={retrain_hour})")

    async def stop(self) -> None:
        """Остановить планировщик."""
        await self._scheduler.stop()

    async def _check_and_retrain(self, target_day: int, target_hour: int) -> None:
        """Проверить, пора ли делать retrain."""
        now = datetime.now(UTC)

        # Проверяем день и час
        if now.weekday() != target_day:
            return

        if now.hour != target_hour:
            return

        # Проверяем, не делали ли уже сегодня
        if self._last_retrain and self._last_retrain.date() == now.date():
            return

        logger.info("Starting scheduled retrain...")
        await self._do_retrain()

    async def _do_retrain(self) -> None:
        """Выполнить retrain."""
        if not self.retrain_callback:
            logger.warning("No retrain callback configured")
            return

        try:
            start_time = datetime.now(UTC)

            await self.retrain_callback()

            duration = (datetime.now(UTC) - start_time).total_seconds()
            self._last_retrain = datetime.now(UTC)
            self._retrain_count += 1

            message = f"✅ Retrain #{self._retrain_count} completed in {duration:.1f}s"
            logger.info(message)

            if self.admin_notify_callback:
                await self.admin_notify_callback(message)

        except Exception as e:
            message = f"❌ Retrain failed: {e}"
            logger.error(message)

            if self.admin_notify_callback:
                await self.admin_notify_callback(message)

    async def _validate_model(self) -> None:
        """Валидировать текущую модель."""
        if not self.validation_callback:
            return

        try:
            await self.validation_callback()
            logger.info("Model validation completed")

        except Exception as e:
            logger.error(f"Model validation failed: {e}")

    async def force_retrain(self) -> None:
        """Принудительно запустить retrain."""
        logger.info("Force retrain requested")
        await self._do_retrain()

    def get_status(self) -> dict[str, Any]:
        """Получить статус планировщика."""
        return {
            "last_retrain": self._last_retrain.isoformat() if self._last_retrain else None,
            "retrain_count": self._retrain_count,
            "scheduler_running": self._scheduler._running,
        }


async def check_signal_outcomes_task(max_signals: int = 50) -> None:
    """
    Задача для проверки исходов сигналов (outcome tracking).
    
    Проверяет сигналы без outcome спустя horizon времени и обновляет их.
    Используется для калибровки модели и адаптации порогов.
    """
    from src.signals.outcome_tracker import OutcomeTracker

    try:
        tracker = OutcomeTracker()
        stats = await tracker.check_pending_signals(max_signals=max_signals)

        if stats["checked"] > 0:
            logger.info(
                f"Outcome tracking: checked={stats['checked']}, "
                f"tp={stats['tp']}, sl={stats['sl']}, expired={stats['expired']}, "
                f"errors={stats['errors']}"
            )
    except Exception as e:
        logger.error(f"Outcome tracking task failed: {e}", exc_info=True)


async def calibrate_thresholds_task(
    lookback_days: int = 7,
    min_samples: int = 10,
) -> None:
    """
    Задача для автоматической калибровки порогов на основе реальных результатов.
    
    Логика:
    - Если win rate высокий (>60%) → снижает порог (больше сигналов)
    - Если win rate низкий (<50%) → повышает порог (строже фильтр)
    - Адаптируется под каждый контекст (symbol_group, regime, timeframe)
    """
    from src.signals.calibration_service import get_calibration_service

    try:
        service = get_calibration_service()
        stats = await service.calibrate_thresholds(
            lookback_days=lookback_days,
            min_samples_per_context=min_samples,
        )

        if stats["updated"] > 0:
            logger.info(
                f"Threshold calibration: updated={stats['updated']}, "
                f"insufficient_data={stats['insufficient_data']}, "
                f"contexts={stats['contexts_analyzed']}"
            )

            # Логируем топ-5 изменений
            for adj in stats["adjustments"][:5]:
                logger.info(
                    f"  {adj['context']}: {adj['old_threshold']:.3f} → {adj['new_threshold']:.3f} "
                    f"(WR={adj['win_rate']:.1%}, n={adj['sample_size']})"
                )
        else:
            logger.debug("Threshold calibration: no updates (insufficient data)")

    except Exception as e:
        logger.error(f"Threshold calibration task failed: {e}", exc_info=True)


async def create_retrain_task(
    symbols: list[str] | None = None,
    days: int = 365,
    model_type: str = "lightgbm",
) -> None:
    """
    Задача для автоматического retrain.
    
    Может быть передана как callback в AutoRetrainScheduler.
    """
    from src.app.train import fetch_training_data, prepare_features_and_labels
    from src.config import Exchange, MarketType
    from src.strategy.ml_engine import DataBalancer, train_model

    settings = get_settings()

    symbols = symbols or [
        "BTC/USDT", "ETH/USDT", "BNB/USDT", "SOL/USDT", "XRP/USDT",
        "ADA/USDT", "DOGE/USDT", "MATIC/USDT", "DOT/USDT", "UNI/USDT",
    ]

    try:
        logger.info(f"Fetching training data for {len(symbols)} symbols...")

        df = await fetch_training_data(
            exchange=Exchange.BINANCE,
            market_type=MarketType.SPOT,
            symbols=symbols,
            timeframe="1h",
            days=days,
        )

        logger.info(f"Preparing features from {len(df)} candles...")
        X, y = prepare_features_and_labels(df, "1h")

        logger.info("Balancing classes...")
        balancer = DataBalancer(strategy="adaptive")
        X_balanced, y_balanced = balancer.balance(X.values, y.values)

        logger.info("Training model...")
        model, result = train_model(
            X=X_balanced,
            y=y_balanced,
            model_type=model_type,
            save_path=settings.model_path,
        )

        logger.info(f"Retrain completed: accuracy={result.metrics.accuracy:.3f}")

    except Exception as e:
        logger.error(f"Retrain task failed: {e}")
        raise

