"""
Планировщик задач 24/7.

Содержит только инфраструктуру планирования.
Бизнес-логика задач вынесена в src/app/tasks/.
"""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from src.config import TimeframeConfig, get_logger, get_settings

logger = get_logger(__name__)

# Type aliases для улучшения читаемости
TaskCoro = Callable[[], Awaitable[None]]


# Re-export tasks for backward compatibility
from src.app.tasks import (
    check_signal_outcomes_task,
    calibrate_thresholds_task,
    watchlist_scan_task,
)
from src.app.tasks.model_retrain import create_retrain_task

# Note: New AsyncScheduler is in src/app/scheduler/scheduler.py
# Old AsyncScheduler below is kept for backward compatibility with ScanScheduler and AutoRetrainScheduler

__all__ = [
    "AsyncScheduler",
    "ScanScheduler",
    "AutoRetrainScheduler",
    "TaskCoro",
    # Legacy re-exports
    "check_signal_outcomes_task",
    "calibrate_thresholds_task",
    "watchlist_scan_task",
    "create_retrain_task",
]


class AsyncScheduler:
    """
    Асинхронный планировщик задач.
    
    Управляет периодическим выполнением фоновых задач:
    - Outcome tracking для калибровки
    - Threshold calibration
    - Watchlist сканирование
    
    Все задачи выполняются в одном event loop без блокировки основного потока.
    """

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
        coro_func: TaskCoro,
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
        scan_callback: Callable[[str], Awaitable[None]],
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
        retrain_callback: TaskCoro | None = None,
        validation_callback: TaskCoro | None = None,
        admin_notify_callback: Callable[[str], Awaitable[None]] | None = None,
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
