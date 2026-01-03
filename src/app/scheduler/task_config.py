"""
Конфигурация задач приложения.

Определяет все задачи, которые должны выполняться scheduler.
"""
from __future__ import annotations

from src.app.scheduler.priority import TaskPriority
from src.app.scheduler.task_registry import TaskConfig


def get_app_task_configs() -> list[TaskConfig]:
    """
    Получить конфигурации всех задач приложения.
    
    Returns:
        Список конфигураций задач
    """
    return [
        # Проверка исходов сигналов (outcome tracking для калибровки)
        TaskConfig(
            name="outcome_tracking",
            interval_seconds=15 * 60,  # каждые 15 минут
            priority=TaskPriority.HIGH,
            timeout_seconds=5 * 60,  # 5 минут timeout
            run_immediately=False,
            max_concurrent=1,
            enabled=True,
        ),
        
        # Автоматическая калибровка порогов
        TaskConfig(
            name="threshold_calibration",
            interval_seconds=2 * 60 * 60,  # каждые 2 часа
            priority=TaskPriority.HIGH,
            timeout_seconds=10 * 60,  # 10 минут timeout
            run_immediately=False,
            max_concurrent=1,
            enabled=True,
        ),
        
        # Сканирование watchlist
        TaskConfig(
            name="watchlist_scan",
            interval_seconds=5 * 60,  # каждые 5 минут
            priority=TaskPriority.CRITICAL,
            timeout_seconds=3 * 60,  # 3 минуты timeout
            run_immediately=False,
            max_concurrent=1,
            enabled=True,
        ),
        
        # Мониторинг состояния каналов уведомлений
        TaskConfig(
            name="channel_health_check",
            interval_seconds=2 * 60,  # каждые 2 минуты
            priority=TaskPriority.NORMAL,
            timeout_seconds=30,  # 30 секунд timeout
            run_immediately=True,
            max_concurrent=1,
            enabled=True,
        ),
        
        # Обработка очереди уведомлений
        TaskConfig(
            name="notification_queue_processing",
            interval_seconds=10,  # каждые 10 секунд (настраивается через settings)
            priority=TaskPriority.CRITICAL,
            timeout_seconds=60,  # 1 минута timeout
            run_immediately=True,
            max_concurrent=1,
            enabled=True,
        ),
        
        # Очистка старых уведомлений
        TaskConfig(
            name="notification_cleanup",
            interval_seconds=24 * 60 * 60,  # раз в день
            priority=TaskPriority.LOW,
            timeout_seconds=30 * 60,  # 30 минут timeout
            run_immediately=False,
            max_concurrent=1,
            enabled=True,
        ),
        
        # ML Worker health check (ERROR-63: мониторинг качества ML)
        TaskConfig(
            name="ml_health_check",
            interval_seconds=60,  # каждую минуту
            priority=TaskPriority.HIGH,
            timeout_seconds=30,  # 30 секунд timeout
            run_immediately=True,  # Проверить сразу на старте
            max_concurrent=1,
            enabled=True,
        ),
    ]


def get_task_config_by_name(name: str) -> TaskConfig | None:
    """
    Получить конфигурацию задачи по имени.
    
    Args:
        name: имя задачи
        
    Returns:
        Конфигурация задачи или None
    """
    configs = get_app_task_configs()
    for config in configs:
        if config.name == name:
            return config
    return None


