"""
Реестр задач для scheduler.

Хранит конфигурацию задач без бизнес-логики.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from src.app.scheduler.priority import TaskPriority

# Type alias для задачи
TaskCoro = Callable[[], Awaitable[None]]


@dataclass
class TaskConfig:
    """
    Конфигурация задачи.
    
    Содержит метаданные задачи без бизнес-логики.
    """

    name: str
    interval_seconds: int
    priority: TaskPriority
    timeout_seconds: int | None = None
    run_immediately: bool = True
    max_concurrent: int = 1
    enabled: bool = True
    # Дополнительные параметры (для расширения)
    extra_config: dict[str, Any] | None = None


class TaskRegistry:
    """
    Реестр задач.
    
    Хранит конфигурацию задач и их callable функции.
    Не знает о бизнес-логике задач.
    """

    def __init__(self) -> None:
        self._configs: dict[str, TaskConfig] = {}
        self._callables: dict[str, TaskCoro] = {}

    def register(self, config: TaskConfig, coro_func: TaskCoro) -> None:
        """
        Зарегистрировать задачу.
        
        Args:
            config: конфигурация задачи
            coro_func: async функция для выполнения
            
        Raises:
            ValueError: если задача с таким именем уже зарегистрирована
        """
        if config.name in self._configs:
            raise ValueError(f"Task '{config.name}' is already registered")
        
        self._configs[config.name] = config
        self._callables[config.name] = coro_func

    def get_config(self, name: str) -> TaskConfig | None:
        """Получить конфигурацию задачи по имени."""
        return self._configs.get(name)

    def get_callable(self, name: str) -> TaskCoro | None:
        """Получить callable функцию задачи по имени."""
        return self._callables.get(name)

    def get_all_configs(self) -> list[TaskConfig]:
        """Получить все конфигурации задач."""
        return list(self._configs.values())

    def get_all_names(self) -> list[str]:
        """Получить имена всех зарегистрированных задач."""
        return list(self._configs.keys())

    def is_registered(self, name: str) -> bool:
        """Проверить, зарегистрирована ли задача."""
        return name in self._configs

    def unregister(self, name: str) -> None:
        """Удалить задачу из реестра."""
        self._configs.pop(name, None)
        self._callables.pop(name, None)

    def clear(self) -> None:
        """Очистить реестр."""
        self._configs.clear()
        self._callables.clear()


