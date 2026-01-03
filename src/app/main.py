"""
Точка входа приложения.
"""
from __future__ import annotations

import asyncio
import signal
import sys
from pathlib import Path
from typing import Any

from src.app.health_server import get_health_server
from src.app.notifier import SignalBroadcaster, UserNotifier
from src.app.scanner import MarketScanner
from src.app.scheduler import AsyncScheduler
from src.app.startup import ensure_startup_requirements
from src.app.state import AppState, HealthStatus
from src.config import get_logger, get_settings, setup_logging
from src.common.logging import bind_request_id
from src.app.services.model_registry import (
    ModelRegistryService,
    RegisterModelRequest,
)
from src.delivery.telegram import create_bot
from src.delivery.telegram.deps import TelegramDeps, create_telegram_deps
from src.ml.runtime import MLWorkerClient
from src.monitoring import get_metrics_collector
from src.strategy.ml_engine import MLModel, load_model

logger = get_logger(__name__)


class Application:
    """
    Основное приложение.
    
    Управляет жизненным циклом всех компонентов системы:
    - Telegram бот
    - ML модель (через MLWorkerClient - отдельный процесс)
    - Планировщик задач
    - Уведомления
    - Health checks
    """

    def __init__(self) -> None:
        self.settings = get_settings()
        self._state = AppState.CREATED
        self._components: dict[str, Any] = {}
        self._degradation_reason: str | None = None
        
        # Components
        self.bot_app = None
        self.notifier: UserNotifier | None = None
        self.broadcaster: SignalBroadcaster | None = None
        self.scheduler: AsyncScheduler | None = None
        self.scanner: MarketScanner | None = None
        self.model: MLModel | None = None  # Kept for backward compatibility
        self.ml_worker: MLWorkerClient | None = None  # New: ML worker process
        self.health_server = None
        self._model_path: Path | None = None  # Path to model file
        
        # Сохраняем глобальную ссылку для доступа из задач
        global _global_app
        _global_app = self
    
    @property
    def state(self) -> AppState:
        """Текущее состояние приложения."""
        return self._state
    
    @property
    def degradation_reason(self) -> str | None:
        """Причина деградации (если в DEGRADED)."""
        return self._degradation_reason
    
    @property
    def ml_worker_healthy(self) -> bool:
        """Проверить, работает ли ML воркер."""
        return self.ml_worker is not None and self.ml_worker.is_running and not self.ml_worker.is_degraded
    
    def is_healthy(self) -> bool:
        """Проверить, работает ли приложение нормально."""
        return self._state in (AppState.RUNNING, AppState.DEGRADED)
    
    def is_running(self) -> bool:
        """Проверить, запущено ли приложение."""
        return self._state == AppState.RUNNING
    
    async def _transition_state(self, new_state: AppState, reason: str | None = None) -> None:
        """Перейти в новое состояние с логированием."""
        old_state = self._state
        self._state = new_state
        self._degradation_reason = reason if new_state == AppState.DEGRADED else None
        logger.info(f"App state transition: {old_state.name} -> {new_state.name}" + 
                   (f" (reason: {reason})" if reason else ""))
    
    def _on_ml_worker_degraded(self) -> None:
        """Callback when ML worker enters DEGRADED state."""
        logger.error("ML Worker entered DEGRADED state")
        if self._state == AppState.RUNNING:
            asyncio.create_task(self._transition_state(AppState.DEGRADED, "ML worker failure"))
    
    def _on_ml_worker_recovered(self) -> None:
        """Callback when ML worker recovers from DEGRADED state."""
        logger.info("ML Worker recovered")
        if self._state == AppState.DEGRADED and self._degradation_reason == "ML worker failure":
            asyncio.create_task(self._transition_state(AppState.RUNNING))
    
    async def _register_model_version(self) -> None:
        """Register the current model version in the database."""
        if not self.ml_worker or not self._model_path:
            return
        
        model_version = self.ml_worker.model_version or "unknown"
        
        # Determine model type from filename
        model_type = "unknown"
        filename = self._model_path.stem.lower()
        if "lightgbm" in filename:
            model_type = "lightgbm"
        elif "random_forest" in filename or "rf_" in filename:
            model_type = "random_forest"
        elif "hybrid" in filename:
            model_type = "hybrid"
        
        try:
            service = ModelRegistryService()
            request = RegisterModelRequest(
                version=model_version,
                model_type=model_type,
                artifact_path=str(self._model_path),
                metrics={},  # Metrics can be populated from model metadata if available
                set_active=True,
            )
            
            response = await service.register_model(request)
            if response.success:
                logger.info(f"Registered model version in DB: {model_version} (active=True)")
            else:
                logger.warning(f"Failed to register model version: {response.error}")
        except Exception as e:
            # Non-critical error - log and continue
            logger.warning(f"Error registering model version: {e}")
    
    def _schedule_tasks(self) -> None:
        """Запланировать все периодические задачи."""
        from src.app.scheduler import AsyncScheduler, TaskRegistry, get_app_task_configs
        from src.app.tasks import (
            check_signal_outcomes_task,
            watchlist_scan_task,
        )
        from src.app.tasks.ml_health_check import make_ml_health_check_task
        from src.app.tasks.threshold_calibration import make_calibrate_thresholds_task
        
        if not self.scheduler:
            return
        
        # Создать реестр задач
        registry = TaskRegistry()
        
        # Получить конфигурации задач
        task_configs = get_app_task_configs()
        
        # Получить calibration_service из _components (если есть)
        calibration_service = self._components.get("calibration_service")
        
        # Зарегистрировать задачи
        for config in task_configs:
            # Пропустить задачи, которые требуют специальной обработки
            if config.name == "watchlist_scan":
                async def watchlist_task() -> None:
                    await watchlist_scan_task(self.broadcaster)
                registry.register(config, watchlist_task)
            elif config.name == "channel_health_check":
                async def channel_health_check() -> None:
                    await self._check_channel_health()
                registry.register(config, channel_health_check)
            elif config.name == "outcome_tracking":
                registry.register(config, check_signal_outcomes_task)
            elif config.name == "threshold_calibration":
                if calibration_service:
                    # Создаём task с явной зависимостью на calibration_service
                    calibration_task = make_calibrate_thresholds_task(calibration_service)
                    registry.register(config, calibration_task)
                else:
                    logger.warning("Calibration service not available, skipping threshold_calibration task")
            elif config.name == "ml_health_check":
                # Создаём task с явной зависимостью на ml_worker
                ml_health_task = make_ml_health_check_task(self.ml_worker)
                registry.register(config, ml_health_task)
            # Остальные задачи обрабатываются в bootstrap
        
        # Scheduled task names that we register manually
        scheduled_tasks = [
            "watchlist_scan",
            "channel_health_check",
            "outcome_tracking",
            "threshold_calibration",
            "ml_health_check",
        ]
        
        # Запланировать задачи через scheduler
        for config in task_configs:
            if config.name in scheduled_tasks:
                coro_func = registry.get_callable(config.name)
                if coro_func:
                    try:
                        self.scheduler.schedule_interval(config, coro_func)
                    except ValueError as e:
                        logger.warning(f"Failed to schedule task '{config.name}': {e}")
    
    async def _check_channel_health(self) -> None:
        """Проверить состояние каналов уведомлений и обновить AppState."""
        try:
            # Получаем компоненты из _components (созданы в start())
            channel_registry = self._components.get("channel_registry")
            health_monitor = self._components.get("channel_health_monitor")
            
            if not channel_registry or not health_monitor:
                logger.debug("Channel registry or health monitor not initialized yet")
                return
            
            # Проверяем доступность каналов
            is_any_available = await channel_registry.is_any_channel_available()
            
            # Получаем health статус всех каналов
            all_health = health_monitor.get_all_channels_health()
            is_any_healthy = any(status.is_available for status in all_health.values())
            
            # Если каналы недоступны, переводим в DEGRADED
            if not is_any_available and not is_any_healthy:
                if self._state == AppState.RUNNING:
                    logger.warning("All notification channels unavailable, transitioning to DEGRADED")
                    await self._transition_state(AppState.DEGRADED)
            elif is_any_available or is_any_healthy:
                # Если каналы восстановились, переводим обратно в RUNNING
                if self._state == AppState.DEGRADED:
                    logger.info("Notification channels restored, transitioning to RUNNING")
                    await self._transition_state(AppState.RUNNING)
        except Exception as e:
            logger.error(f"Error checking channel health: {e}", exc_info=True)

    async def start(self) -> None:
        """Запустить приложение."""
        await self._transition_state(AppState.STARTING)
        
        # Устанавливаем request_id для процесса старта
        with bind_request_id("boot"):
            logger.info("Starting Crypto Signal Bot...")
            
            # Проверка предварительных требований (DB, config)
            if not await ensure_startup_requirements():
                await self._transition_state(AppState.FAILED)
                raise SystemExit("Startup validation failed")

            # Запускаем health server (для k8s/docker health checks)
            self.health_server = get_health_server(host="0.0.0.0", port=8080)
            self.health_server.start()
            self._components["health_server"] = self.health_server
            
            # Запускаем Prometheus metrics server
            metrics_collector = get_metrics_collector(port=8000)
            metrics_collector.start_server()
            self._components["metrics"] = metrics_collector

        # Создаём ML strategy components ДО загрузки модели (для DI)
        from src.strategy.ml_engine.threshold_manager import AdaptiveThresholdManager
        from src.strategy.ml_engine.decision_logger import DecisionLogger
        from src.strategy.ml_engine.confidence_adjuster import ConfidenceAdjuster
        from src.signals.calibration_service import CalibrationService
        
        threshold_manager = AdaptiveThresholdManager()
        decision_logger = DecisionLogger()
        confidence_adjuster = ConfidenceAdjuster(decision_logger=decision_logger)
        calibration_service = CalibrationService(
            threshold_manager=threshold_manager,
            decision_logger=decision_logger,
        )
        
        self._components["threshold_manager"] = threshold_manager
        self._components["decision_logger"] = decision_logger
        self._components["confidence_adjuster"] = confidence_adjuster
        self._components["calibration_service"] = calibration_service

        # Находим модель (если есть)
        model_path = Path(self.settings.model_path)
        model_files = list(model_path.glob("*.joblib")) if model_path.exists() else []
        ml_worker_started = False

        if model_files:
            # Берём последнюю по дате
            self._model_path = max(model_files, key=lambda p: p.stat().st_mtime)
            logger.info(f"Found model: {self._model_path}")
            
            # Создаём ML Worker Client (вместо прямой загрузки модели)
            self.ml_worker = MLWorkerClient(
                model_path=self._model_path,
                on_degraded=self._on_ml_worker_degraded,
                on_recovered=self._on_ml_worker_recovered,
            )
            
            # Запускаем ML Worker (отдельный процесс)
            ml_worker_started = await self.ml_worker.start()
            if ml_worker_started:
                self._components["ml_worker"] = self.ml_worker
                logger.info(f"ML Worker started, version: {self.ml_worker.model_version}")
                
                # Регистрируем версию модели в БД (ERROR-61: model version as entity)
                await self._register_model_version()
                
                # Для обратной совместимости загружаем модель в основной процесс
                # только для компонентов, которым ещё не мигрировали на worker
                # TODO: Убрать после полной миграции
                self.model = load_model(
                    self._model_path,
                    threshold_manager=threshold_manager,
                    confidence_adjuster=confidence_adjuster,
                    decision_logger=decision_logger,
                )
                self._components["model"] = self.model
            else:
                logger.error("Failed to start ML Worker")
                self.ml_worker = None
        else:
            logger.warning(
                "No trained model found. Bot will run in DEGRADED mode. "
                "Signals will not be generated until model is trained."
            )
            self._model_path = None
            self.model = None

        # Создаём Telegram бота с явными зависимостями
        telegram_deps = create_telegram_deps()
        self._components["telegram_deps"] = telegram_deps
        
        self.bot_app = create_bot(deps=telegram_deps)
        await self.bot_app.initialize()
        await self.bot_app.start()
        self._components["telegram_bot"] = self.bot_app

        # Создаём notification infrastructure (для health check)
        from src.app.notifications.channel_registry import ChannelRegistry
        from src.app.notifications.channel_health import ChannelHealthMonitor
        
        channel_registry = ChannelRegistry()
        health_monitor = ChannelHealthMonitor()
        self._components["channel_registry"] = channel_registry
        self._components["channel_health_monitor"] = health_monitor

        # Создаём notifier и остальные компоненты
        if ml_worker_started and self.model:
            self.notifier = UserNotifier(self.bot_app.bot)
            await self.notifier.start()
            self.broadcaster = SignalBroadcaster(self.notifier)
            self._components["notifier"] = self.notifier
            self._components["broadcaster"] = self.broadcaster

            # Создаём signal event service и scanner
            from src.app.services.signal_events import SignalEventService
            
            signal_event_service = SignalEventService()
            self._components["signal_event_service"] = signal_event_service
            
            self.scanner = MarketScanner(self.model, event_service=signal_event_service)
            self._components["scanner"] = self.scanner

            # Store calibration_service in bot_data for admin handlers
            self.bot_app.bot_data["calibration_service"] = calibration_service

            # Создаём scheduler с dependency injection
            loop = asyncio.get_running_loop()
            metrics = get_metrics_collector()
            self.scheduler = AsyncScheduler(metrics=metrics, loop=loop)
            await self.scheduler.start()
            self._components["scheduler"] = self.scheduler

            # Планируем периодические задачи
            self._schedule_tasks()

            # NOTE: Периодические сканы запускаются динамически на основе
            # настроек пользователей через scanner и scheduler

            # Запускаем polling
            await self.bot_app.updater.start_polling(drop_pending_updates=True)

            # Переходим в состояние RUNNING
            await self._transition_state(AppState.RUNNING)
            logger.info("Bot started successfully. Press Ctrl+C to stop.")
        else:
            # Без модели или с неработающим воркером - DEGRADED режим
            await self.bot_app.updater.start_polling(drop_pending_updates=True)
            reason = "No ML model" if not self._model_path else "ML worker failed to start"
            await self._transition_state(AppState.DEGRADED, reason)
            logger.warning(
                f"Bot started in DEGRADED mode ({reason}). "
                "Commands work, but scanning is disabled."
            )

    async def stop(self) -> None:
        """Остановить приложение."""
        await self._transition_state(AppState.STOPPING)
        logger.info("Stopping bot...")

        if self.scheduler:
            await self.scheduler.stop()

        if self.notifier:
            await self.notifier.stop()

        if self.bot_app:
            await self.bot_app.updater.stop()
            await self.bot_app.stop()
            await self.bot_app.shutdown()

        # Останавливаем ML Worker (если запущен)
        if self.ml_worker:
            logger.info("Stopping ML worker...")
            await self.ml_worker.stop()

        if self.health_server:
            self.health_server.stop()

        self._components.clear()
        await self._transition_state(AppState.STOPPED)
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
