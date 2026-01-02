"""
Точка входа приложения.
"""
from __future__ import annotations

import asyncio
import signal
import sys
from pathlib import Path

from src.app.notifier import SignalBroadcaster, UserNotifier
from src.app.scanner import MarketScanner
from src.app.scheduler import AsyncScheduler
from src.config import get_logger, get_settings, setup_logging
from src.delivery.telegram import create_bot
from src.strategy.ml_engine import MLModel, load_model

logger = get_logger(__name__)


class Application:
    """Основное приложение."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.bot_app = None
        self.notifier: UserNotifier | None = None
        self.broadcaster: SignalBroadcaster | None = None
        self.scheduler: AsyncScheduler | None = None
        self.scanner: MarketScanner | None = None
        self.model: MLModel | None = None

    async def start(self) -> None:
        """Запустить приложение."""
        logger.info("Starting Crypto Signal Bot...")

        # Загружаем модель (если есть)
        model_path = Path(self.settings.model_path)
        model_files = list(model_path.glob("*.joblib")) if model_path.exists() else []

        if model_files:
            # Берём последнюю по дате
            latest_model = max(model_files, key=lambda p: p.stat().st_mtime)
            self.model = load_model(latest_model)
            logger.info(f"Loaded model: {latest_model}")
        else:
            logger.warning("No trained model found. Signals will not be generated.")
            self.model = None

        # Создаём Telegram бота
        self.bot_app = create_bot()
        await self.bot_app.initialize()
        await self.bot_app.start()

        # Создаём notifier
        if self.model:
            self.notifier = UserNotifier(self.bot_app.bot)
            await self.notifier.start()
            self.broadcaster = SignalBroadcaster(self.notifier)

            # Создаём scanner
            self.scanner = MarketScanner(self.model)

            # Создаём scheduler
            self.scheduler = AsyncScheduler()
            await self.scheduler.start()

            # Планируем проверку исходов сигналов каждые 15 минут (outcome tracking для калибровки)
            from src.app.scheduler import calibrate_thresholds_task, check_signal_outcomes_task
            self.scheduler.schedule_interval(
                name="outcome_tracking",
                coro_func=check_signal_outcomes_task,
                interval_seconds=15 * 60,  # каждые 15 минут
                run_immediately=False,  # первый раз через 15 минут после старта
            )

            # Планируем автоматическую калибровку порогов каждые 2 часа
            # Адаптирует thresholds на основе win rate в разных контекстах (regime, symbol_group, etc)
            self.scheduler.schedule_interval(
                name="threshold_calibration",
                coro_func=calibrate_thresholds_task,
                interval_seconds=2 * 60 * 60,  # каждые 2 часа
                run_immediately=False,  # первый раз через 2 часа после старта
            )

            # TODO: Запланировать периодические сканы
            # Это будет делаться динамически на основе настроек пользователей

        # Запускаем polling
        await self.bot_app.updater.start_polling(drop_pending_updates=True)

        logger.info("Bot started successfully. Press Ctrl+C to stop.")

    async def stop(self) -> None:
        """Остановить приложение."""
        logger.info("Stopping bot...")

        if self.scheduler:
            await self.scheduler.stop()

        if self.notifier:
            await self.notifier.stop()

        if self.bot_app:
            await self.bot_app.updater.stop()
            await self.bot_app.stop()
            await self.bot_app.shutdown()

        logger.info("Bot stopped")


async def main() -> None:
    """Главная функция."""
    settings = get_settings()
    setup_logging(settings)

    app = Application()

    # Ждём сигнала остановки
    stop_event = asyncio.Event()

    def signal_handler(sig, frame):
        logger.info(f"Received signal {sig}, shutting down...")
        stop_event.set()

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    await app.start()
    await stop_event.wait()
    await app.stop()


def run() -> None:
    """Запуск asyncio event loop."""
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")
        sys.exit(0)
    except Exception as e:
        logger.exception(f"Fatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    run()
