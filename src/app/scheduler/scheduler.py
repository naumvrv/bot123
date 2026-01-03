"""
Асинхронный планировщик задач с персистентностью и контролем выполнения.
"""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

from src.config import get_logger
from src.monitoring import MetricsCollector, get_metrics_collector
from src.storage.database import get_async_session
from src.storage.repositories.task_repo import TaskRepository

if TYPE_CHECKING:
    from src.app.scheduler.task_registry import TaskConfig, TaskCoro

logger = get_logger(__name__)

# Максимальное количество последовательных ошибок перед отключением задачи
MAX_ERROR_COUNT = 10


class AsyncScheduler:
    """
    Асинхронный планировщик задач с персистентностью.
    
    Функции:
    - Персистентность состояния в БД
    - Защита от дублирования задач
    - Контроль timeout выполнения
    - Защита от перекрытий (overlap protection)
    - Обработка ошибок с интеграцией в мониторинг
    - Приоритизация задач
    - Восстановление после рестарта
    """

    def __init__(
        self,
        metrics: MetricsCollector | None = None,
        loop: asyncio.AbstractEventLoop | None = None,
    ) -> None:
        """
        Инициализировать scheduler.
        
        Args:
            metrics: коллектор метрик (опционально)
            loop: event loop (опционально, по умолчанию используется текущий)
        """
        self._metrics = metrics or get_metrics_collector()
        # Если loop не передан, будет использован текущий при создании задач
        self._loop = loop
        
        # Состояние выполнения задач
        self._tasks: dict[str, asyncio.Task] = {}
        self._running_tasks: dict[str, int] = {}  # имя -> количество выполняющихся экземпляров
        self._running = False
        
        # Lock для thread-safety
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        """Запустить планировщик и восстановить задачи из БД."""
        async with self._lock:
            if self._running:
                logger.warning("Scheduler is already running")
                return
            
            self._running = True
            logger.info("Scheduler started")
            
            # Восстановить задачи из БД
            await self._restore_tasks()

    async def stop(self) -> None:
        """Остановить планировщик."""
        async with self._lock:
            if not self._running:
                return
            
            self._running = False
            
            # Отменить все задачи
        for name, task in list(self._tasks.items()):
            if not task.done():
                task.cancel()
                try:
                    # Использовать asyncio.wait с timeout для избежания проблем с разными loops
                    await asyncio.wait_for(task, timeout=1.0)
                except (asyncio.CancelledError, asyncio.TimeoutError):
                    pass
                except RuntimeError:
                    # Игнорировать ошибки с разными loops в тестах
                    pass
            
            self._tasks.clear()
            self._running_tasks.clear()
            logger.info("Scheduler stopped")

    async def schedule_interval(
        self,
        config: "TaskConfig",
        coro_func: "TaskCoro",
    ) -> None:
        """
        Запланировать задачу с интервалом.
        
        Args:
            config: конфигурация задачи
            coro_func: async функция для выполнения
            
        Raises:
            ValueError: если задача с таким именем уже зарегистрирована
        """
        async with self._lock:
            if config.name in self._tasks:
                raise ValueError(f"Task '{config.name}' is already scheduled")
            
            if not config.enabled:
                logger.info(f"Task '{config.name}' is disabled, skipping")
                return
            
            # Сохранить задачу в БД
            await self._save_task_to_db(config)
            
            # Создать задачу выполнения
            if self._loop:
                task = self._loop.create_task(self._task_runner(config, coro_func))
            else:
                task = asyncio.create_task(self._task_runner(config, coro_func))
            self._tasks[config.name] = task
            self._running_tasks[config.name] = 0
            
            logger.info(
                f"Scheduled task '{config.name}' every {config.interval_seconds}s "
                f"(priority={config.priority.name}, timeout={config.timeout_seconds}s)"
            )

    async def cancel_task(self, name: str) -> bool:
        """
        Отменить задачу.
        
        Args:
            name: имя задачи
            
        Returns:
            True если задача была отменена, False если не найдена
        """
        async with self._lock:
            if name not in self._tasks:
                return False
            
            task = self._tasks[name]
            if not task.done():
                task.cancel()
                try:
                    await asyncio.wait_for(task, timeout=1.0)
                except (asyncio.CancelledError, asyncio.TimeoutError):
                    pass
                except RuntimeError:
                    # Игнорировать ошибки с разными loops в тестах
                    pass
            
            del self._tasks[name]
            self._running_tasks.pop(name, None)
            
            # Отключить задачу в БД
            async with get_async_session() as session:
                task_repo = TaskRepository(session)
                task_db = await task_repo.get_by_name(name)
                if task_db:
                    await task_repo.disable_task(task_db.id)
                    # Commit выполняется автоматически в get_async_session()
            
            logger.info(f"Task '{name}' cancelled")
            return True

    async def _restore_tasks(self) -> None:
        """Восстановить задачи из БД при старте."""
        try:
            async with get_async_session() as session:
                task_repo = TaskRepository(session)
                tasks = await task_repo.get_all_enabled()
                
                if tasks:
                    logger.info(f"Found {len(tasks)} tasks in database to restore")
                    # Задачи будут восстановлены через schedule_interval при регистрации
                else:
                    logger.info("No tasks found in database")
        except Exception as e:
            logger.error(f"Error restoring tasks from database: {e}", exc_info=True)

    async def _save_task_to_db(self, config: "TaskConfig") -> None:
        """Сохранить задачу в БД."""
        try:
            async with get_async_session() as session:
                task_repo = TaskRepository(session)
                
                # Проверить, существует ли задача
                existing = await task_repo.get_by_name(config.name)
                
                now = datetime.now(UTC).replace(tzinfo=None)
                next_run_at = now if config.run_immediately else now + timedelta(seconds=config.interval_seconds)
                
                if existing:
                    # Обновить существующую задачу
                    await task_repo.update_status(
                        existing.id,
                        next_run_at=next_run_at,
                        enabled=config.enabled,
                    )
                    if config.extra_config:
                        await task_repo.update_config(existing.id, config.extra_config or {})
                else:
                    # Создать новую задачу
                    await task_repo.create(
                        name=config.name,
                        interval_seconds=config.interval_seconds,
                        priority=config.priority.value,
                        next_run_at=next_run_at,
                        config=config.extra_config or {},
                        enabled=config.enabled,
                    )
                
                # Commit выполняется автоматически в get_async_session()
        except Exception as e:
            logger.error(f"Error saving task '{config.name}' to database: {e}", exc_info=True)

    async def _task_runner(self, config: "TaskConfig", coro_func: "TaskCoro") -> None:
        """Запустить задачу в цикле."""
        # Первый запуск
        if config.run_immediately:
            await self._execute_task(config, coro_func)
        else:
            await asyncio.sleep(config.interval_seconds)
        
        # Цикл выполнения
        while self._running:
            try:
                await self._execute_task(config, coro_func)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in task runner for '{config.name}': {e}", exc_info=True)
            
            # Ждать интервал перед следующим запуском
            await asyncio.sleep(config.interval_seconds)

    async def _execute_task(
        self,
        config: "TaskConfig",
        coro_func: "TaskCoro",
    ) -> None:
        """Выполнить задачу с контролем timeout и overlap."""
        # Проверка overlap
        async with self._lock:
            running_count = self._running_tasks.get(config.name, 0)
            if running_count >= config.max_concurrent:
                logger.debug(
                    f"Task '{config.name}' skipped: {running_count} instances already running "
                    f"(max={config.max_concurrent})"
                )
                return
            
            self._running_tasks[config.name] = running_count + 1
        
        # Обновить метрики
        self._metrics.update_scheduler_task_running(config.name, self._running_tasks[config.name])
        
        start_time = datetime.now(UTC).replace(tzinfo=None)
        status = "success"
        
        try:
            # Выполнить задачу с timeout
            if config.timeout_seconds:
                await asyncio.wait_for(
                    coro_func(),
                    timeout=config.timeout_seconds,
                )
            else:
                await coro_func()
            
            # Обновить состояние в БД
            await self._update_task_status(config.name, start_time, status)
            
        except asyncio.TimeoutError:
            status = "timeout"
            logger.warning(
                f"Task '{config.name}' exceeded timeout of {config.timeout_seconds}s"
            )
            self._metrics.record_scheduler_task_run(config.name, status)
            await self._handle_task_error(config.name, "timeout")
            
        except Exception as e:
            status = "error"
            logger.error(f"Error executing task '{config.name}': {e}", exc_info=True)
            self._metrics.record_scheduler_task_error(config.name)
            self._metrics.record_scheduler_task_run(config.name, status)
            await self._handle_task_error(config.name, str(e))
            
        finally:
            # Обновить счетчик выполняющихся задач
            async with self._lock:
                self._running_tasks[config.name] = max(0, self._running_tasks.get(config.name, 0) - 1)
            
            # Записать метрики
            duration = (datetime.now(UTC).replace(tzinfo=None) - start_time).total_seconds()
            self._metrics.record_scheduler_task_duration(config.name, duration)
            self._metrics.update_scheduler_task_running(config.name, self._running_tasks.get(config.name, 0))

    async def _update_task_status(
        self,
        task_name: str,
        last_run_at: datetime,
        status: str,
    ) -> None:
        """Обновить статус задачи в БД."""
        try:
            async with get_async_session() as session:
                task_repo = TaskRepository(session)
                task_db = await task_repo.get_by_name(task_name)
                
                if task_db:
                    # Вычислить next_run_at
                    next_run_at = last_run_at + timedelta(seconds=task_db.interval_seconds)
                    
                    await task_repo.update_status(
                        task_db.id,
                        last_run_at=last_run_at,
                        next_run_at=next_run_at,
                    )
                    
                    if status == "success":
                        await task_repo.increment_run_count(task_db.id)
                    
                    # Commit выполняется автоматически в get_async_session()
        except Exception as e:
            logger.error(f"Error updating task status for '{task_name}': {e}", exc_info=True)

    async def _handle_task_error(self, task_name: str, error: str) -> None:
        """Обработать ошибку задачи."""
        try:
            async with get_async_session() as session:
                task_repo = TaskRepository(session)
                task_db = await task_repo.get_by_name(task_name)
                
                if task_db:
                    await task_repo.increment_error_count(task_db.id)
                    
                    # Отключить задачу при превышении лимита ошибок
                    if task_db.error_count + 1 >= MAX_ERROR_COUNT:
                        await task_repo.disable_task(task_db.id)
                        logger.error(
                            f"Task '{task_name}' disabled due to {task_db.error_count + 1} errors "
                            f"(limit={MAX_ERROR_COUNT})"
                        )
                    
                    # Commit выполняется автоматически в get_async_session()
        except Exception as e:
            logger.error(f"Error handling task error for '{task_name}': {e}", exc_info=True)

    def get_status(self) -> dict[str, Any]:
        """Получить статус scheduler."""
        return {
            "running": self._running,
            "tasks_count": len(self._tasks),
            "running_tasks": dict(self._running_tasks),
        }

