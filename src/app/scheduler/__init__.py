"""
Scheduler module.

Содержит планировщик задач и связанные компоненты.
"""
from src.app.scheduler.priority import TaskPriority
from src.app.scheduler.scheduler import AsyncScheduler
from src.app.scheduler.task_config import get_app_task_configs
from src.app.scheduler.task_registry import TaskConfig, TaskRegistry

__all__ = [
    "AsyncScheduler",
    "TaskPriority",
    "TaskConfig",
    "TaskRegistry",
    "get_app_task_configs",
]


