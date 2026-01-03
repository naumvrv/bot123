"""
Application bootstrap module.

Handles dependency wiring and component initialization.
Separates configuration and wiring from Application class.
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING, Any

from src.app.health_server import get_health_server
from src.app.notifications import TelegramNotificationChannel
from src.app.notifications.channel_health import ChannelHealthMonitor
from src.app.notifications.channel_registry import ChannelRegistry
from src.app.notifications.delivery_service import DeliveryService
from src.app.notifications.rate_limiter import GlobalRateLimiter
from src.app.notifications.service import NotificationService
from src.app.notifications.template_engine import TemplateEngine
from src.app.startup import validate_startup
from src.config import get_logger, get_settings, Settings

if TYPE_CHECKING:
    from src.app.notifications import NotificationChannel
    from src.ml.storage import ModelStorage
    from src.strategy.ml_engine import MLModel
    from telegram import Bot

logger = get_logger(__name__)


async def load_ml_model(settings: Settings) -> "MLModel | None":
    """
    Load ML model asynchronously.
    
    Args:
        settings: Application settings
        
    Returns:
        Loaded model or None if not available
    """
    from src.strategy.ml_engine import load_model_async
    
    model_path = Path(settings.model_path)
    
    if not model_path.exists():
        logger.warning(f"Model directory not found: {model_path}")
        return None
    
    model_files = list(model_path.glob("*.joblib"))
    if not model_files:
        logger.warning("No model files found")
        return None
    
    # Get the latest model
    latest_model = max(model_files, key=lambda p: p.stat().st_mtime)
    logger.info(f"Loading model: {latest_model}")
    
    model = await load_model_async(latest_model)
    return model


async def create_telegram_bot(settings: Settings) -> tuple[Any, Any]:
    """
    Create and initialize Telegram bot.
    
    Args:
        settings: Application settings
        
    Returns:
        Tuple of (initialized telegram Application, TelegramDeps)
    """
    from src.delivery.telegram import create_bot
    from src.delivery.telegram.deps import create_telegram_deps
    
    telegram_deps = create_telegram_deps()
    bot_app = create_bot(deps=telegram_deps)
    await bot_app.initialize()
    await bot_app.start()
    
    return bot_app, telegram_deps


def create_notification_channel(bot: "Bot") -> "NotificationChannel":
    """
    Create notification channel.
    
    Args:
        bot: Telegram bot instance
        
    Returns:
        NotificationChannel implementation
    """
    return TelegramNotificationChannel(bot)


async def bootstrap_components(settings: Settings) -> dict[str, Any]:
    """
    Bootstrap all application components.
    
    Args:
        settings: Application settings
        
    Returns:
        Dictionary of initialized components
    """
    components: dict[str, Any] = {}
    
    # 1. Validate startup requirements
    startup_result = await validate_startup()
    if not startup_result.success:
        raise RuntimeError(
            f"Startup validation failed: {', '.join(startup_result.errors)}"
        )
    components["startup_result"] = startup_result
    
    # 2. Start health server
    health_server = get_health_server(host="0.0.0.0", port=8080)
    try:
        loop = asyncio.get_running_loop()
        health_server.start(main_loop=loop)
    except RuntimeError:
        health_server.start()
    components["health_server"] = health_server
    
    # 3. Start metrics server
    try:
        from src.monitoring import get_metrics_collector
        metrics = get_metrics_collector(port=8000)
        metrics.start_server()
        components["metrics"] = metrics
    except Exception as e:
        logger.warning(f"Could not start metrics server: {e}")
    
    # 4. Load ML model
    model = await load_ml_model(settings)
    components["model"] = model
    
    # 5. Create Telegram bot with deps
    bot_app, telegram_deps = await create_telegram_bot(settings)
    components["bot_app"] = bot_app
    components["telegram_deps"] = telegram_deps
    
    # 6. Create notification channel and register it
    notification_channel = create_notification_channel(bot_app.bot)
    components["notification_channel"] = notification_channel
    
    # 6.1. Initialize channel registry and register Telegram channel
    channel_registry = ChannelRegistry()
    channel_registry.register("telegram", notification_channel)
    components["channel_registry"] = channel_registry
    
    # 6.2. Initialize notification system components
    rate_limiter = GlobalRateLimiter()
    template_engine = TemplateEngine()
    health_monitor = ChannelHealthMonitor()
    
    components["notification_rate_limiter"] = rate_limiter
    components["template_engine"] = template_engine
    components["channel_health_monitor"] = health_monitor
    
    delivery_service = DeliveryService(
        channel_registry=channel_registry,
        rate_limiter=rate_limiter,
        health_monitor=health_monitor,
    )
    
    notification_service = NotificationService(
        delivery_service=delivery_service,
        template_engine=template_engine,
        channel_registry=channel_registry,
        concurrency_limit=settings.notification_concurrency_limit,
    )
    components["notification_service"] = notification_service
    components["delivery_service"] = delivery_service
    
    # 7. Create notifier (deprecated, for backward compatibility) and broadcaster
    if model:
        from src.app.notifier import SignalBroadcaster, UserNotifier
        
        # Старый notifier для обратной совместимости (deprecated)
        notifier = UserNotifier(bot_app.bot)
        await notifier.start()
        components["notifier"] = notifier
        
        # Новый broadcaster с поддержкой новой системы
        broadcaster = SignalBroadcaster(
            notifier=notifier,  # Старый для обратной совместимости
            notification_service=notification_service,  # Новый
        )
        components["broadcaster"] = broadcaster
        
        # 8. Create scanner
        from src.app.scanner import MarketScanner
        scanner = MarketScanner(model)
        components["scanner"] = scanner
        
        # 9. Create scheduler
        import asyncio
        from src.app.scheduler.scheduler import AsyncScheduler
        from src.app.scheduler.task_config import get_app_task_configs, get_task_config_by_name
        from src.app.scheduler.task_registry import TaskRegistry
        from src.monitoring import get_metrics_collector
        from src.app.tasks.notification_worker import process_notification_queue_task
        from src.app.tasks.notification_cleanup import cleanup_old_notifications_task
        
        loop = asyncio.get_running_loop()
        metrics = get_metrics_collector()
        scheduler = AsyncScheduler(metrics=metrics, loop=loop)
        await scheduler.start()
        components["scheduler"] = scheduler
        
        # 9.1. Создать реестр задач
        registry = TaskRegistry()
        
        # 9.2. Зарегистрировать задачи уведомлений
        notification_queue_config = get_task_config_by_name("notification_queue_processing")
        if notification_queue_config:
            # Обновить интервал из settings
            notification_queue_config.interval_seconds = settings.notification_worker_interval_s
            registry.register(
                notification_queue_config,
                lambda: process_notification_queue_task(delivery_service),
            )
        
        cleanup_config = get_task_config_by_name("notification_cleanup")
        if cleanup_config:
            registry.register(cleanup_config, cleanup_old_notifications_task)
        
        # 9.3. Запланировать задачи через scheduler
        for config_name in ["notification_queue_processing", "notification_cleanup"]:
            config = registry.get_config(config_name)
            coro_func = registry.get_callable(config_name)
            if config and coro_func:
                try:
                    scheduler.schedule_interval(config, coro_func)
                except ValueError as e:
                    logger.warning(f"Failed to schedule task '{config_name}': {e}")
    
    return components


async def shutdown_components(components: dict[str, Any]) -> None:
    """
    Gracefully shutdown all components.
    
    Args:
        components: Dictionary of components to shutdown
    """
    # Stop scheduler
    if scheduler := components.get("scheduler"):
        await scheduler.stop()
    
    # Stop notifier
    if notifier := components.get("notifier"):
        await notifier.stop()
    
    # Stop Telegram bot
    if bot_app := components.get("bot_app"):
        if bot_app.updater:
            await bot_app.updater.stop()
        await bot_app.stop()
        await bot_app.shutdown()
    
    # Stop health server
    if health_server := components.get("health_server"):
        health_server.stop()
    
    logger.info("All components shutdown complete")
