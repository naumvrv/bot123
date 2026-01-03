"""
Тесты для scheduler.
"""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.app.scheduler.priority import TaskPriority
from src.app.scheduler.scheduler import AsyncScheduler
from src.app.scheduler.task_registry import TaskConfig, TaskRegistry


class TestTaskRegistry:
    """Тесты для TaskRegistry."""

    def test_register_task(self) -> None:
        """Тест регистрации задачи."""
        registry = TaskRegistry()
        config = TaskConfig(
            name="test_task",
            interval_seconds=60,
            priority=TaskPriority.NORMAL,
        )
        
        async def task_func() -> None:
            pass
        
        registry.register(config, task_func)
        
        assert registry.is_registered("test_task")
        assert registry.get_config("test_task") == config
        assert registry.get_callable("test_task") == task_func

    def test_register_duplicate_raises_error(self) -> None:
        """Тест, что регистрация дубликата вызывает ошибку."""
        registry = TaskRegistry()
        config = TaskConfig(
            name="test_task",
            interval_seconds=60,
            priority=TaskPriority.NORMAL,
        )
        
        async def task_func() -> None:
            pass
        
        registry.register(config, task_func)
        
        with pytest.raises(ValueError, match="already registered"):
            registry.register(config, task_func)

    def test_get_all_configs(self) -> None:
        """Тест получения всех конфигураций."""
        registry = TaskRegistry()
        
        configs = [
            TaskConfig(name=f"task_{i}", interval_seconds=60, priority=TaskPriority.NORMAL)
            for i in range(3)
        ]
        
        for config in configs:
            async def task_func() -> None:
                pass
            registry.register(config, task_func)
        
        all_configs = registry.get_all_configs()
        assert len(all_configs) == 3
        assert all(c.name in ["task_0", "task_1", "task_2"] for c in all_configs)

    def test_unregister(self) -> None:
        """Тест удаления задачи из реестра."""
        registry = TaskRegistry()
        config = TaskConfig(
            name="test_task",
            interval_seconds=60,
            priority=TaskPriority.NORMAL,
        )
        
        async def task_func() -> None:
            pass
        
        registry.register(config, task_func)
        assert registry.is_registered("test_task")
        
        registry.unregister("test_task")
        assert not registry.is_registered("test_task")
        assert registry.get_config("test_task") is None


class TestAsyncScheduler:
    """Тесты для AsyncScheduler."""

    @pytest.fixture
    def mock_metrics(self) -> MagicMock:
        """Мок для MetricsCollector."""
        metrics = MagicMock()
        metrics.record_scheduler_task_error = MagicMock()
        metrics.record_scheduler_task_duration = MagicMock()
        metrics.record_scheduler_task_run = MagicMock()
        metrics.update_scheduler_task_running = MagicMock()
        return metrics

    @pytest.fixture
    def scheduler(self, mock_metrics: MagicMock) -> AsyncScheduler:
        """Создать scheduler для тестов."""
        # Передать None, чтобы scheduler использовал текущий loop из pytest-asyncio
        return AsyncScheduler(metrics=mock_metrics, loop=None)

    @pytest.mark.asyncio
    async def test_start_stop(self, scheduler: AsyncScheduler) -> None:
        """Тест запуска и остановки scheduler."""
        await scheduler.start()
        assert scheduler._running is True
        
        await scheduler.stop()
        assert scheduler._running is False

    @pytest.mark.asyncio
    async def test_schedule_task(self, scheduler: AsyncScheduler) -> None:
        """Тест планирования задачи."""
        await scheduler.start()
        
        config = TaskConfig(
            name="test_task",
            interval_seconds=1,
            priority=TaskPriority.NORMAL,
            run_immediately=False,
        )
        
        call_count = 0
        
        async def task_func() -> None:
            nonlocal call_count
            call_count += 1
        
        # Мок для БД операций
        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()
        
        with patch("src.app.scheduler.scheduler.get_async_session") as mock_session:
            mock_session.return_value.__aenter__.return_value = mock_session_obj
            mock_session.return_value.__aexit__.return_value = None
            
            # Мок для TaskRepository
            with patch("src.app.scheduler.scheduler.TaskRepository") as mock_repo_class:
                mock_repo = AsyncMock()
                mock_repo.get_by_name = AsyncMock(return_value=None)
                mock_repo.create = AsyncMock()
                mock_repo_class.return_value = mock_repo
                
                await scheduler.schedule_interval(config, task_func)
                
                # Дать задаче время на инициализацию
                await asyncio.sleep(0.1)
                
                assert "test_task" in scheduler._tasks
        
        await scheduler.stop()

    @pytest.mark.asyncio
    async def test_duplicate_task_raises_error(self, scheduler: AsyncScheduler) -> None:
        """Тест, что дублирование задачи вызывает ошибку."""
        await scheduler.start()
        
        config = TaskConfig(
            name="test_task",
            interval_seconds=60,
            priority=TaskPriority.NORMAL,
        )
        
        async def task_func() -> None:
            pass
        
        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()
        
        with patch("src.app.scheduler.scheduler.get_async_session") as mock_session:
            mock_session.return_value.__aenter__.return_value = mock_session_obj
            mock_session.return_value.__aexit__.return_value = None
            
            with patch("src.app.scheduler.scheduler.TaskRepository") as mock_repo_class:
                mock_repo = AsyncMock()
                mock_repo.get_by_name = AsyncMock(return_value=None)
                mock_repo.create = AsyncMock()
                mock_repo_class.return_value = mock_repo
                
                await scheduler.schedule_interval(config, task_func)
                
                with pytest.raises(ValueError, match="already scheduled"):
                    await scheduler.schedule_interval(config, task_func)
        
        await scheduler.stop()

    @pytest.mark.asyncio
    async def test_task_timeout(self, scheduler: AsyncScheduler, mock_metrics: MagicMock) -> None:
        """Тест timeout для задачи."""
        await scheduler.start()
        
        config = TaskConfig(
            name="timeout_task",
            interval_seconds=1,
            priority=TaskPriority.NORMAL,
            timeout_seconds=0.1,
            run_immediately=True,
        )
        
        async def slow_task() -> None:
            await asyncio.sleep(1.0)  # Дольше timeout
        
        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()
        
        with patch("src.app.scheduler.scheduler.get_async_session") as mock_session:
            mock_session.return_value.__aenter__.return_value = mock_session_obj
            mock_session.return_value.__aexit__.return_value = None
            
            with patch("src.app.scheduler.scheduler.TaskRepository") as mock_repo_class:
                mock_repo = AsyncMock()
                mock_repo.get_by_name = AsyncMock(return_value=None)
                mock_repo.create = AsyncMock()
                mock_repo.update_status = AsyncMock()
                mock_repo.increment_run_count = AsyncMock()
                mock_repo_class.return_value = mock_repo
                
                await scheduler.schedule_interval(config, slow_task)
                
                # Дать задаче время на timeout
                await asyncio.sleep(0.3)
                
                # Проверить, что timeout был зафиксирован
                mock_metrics.record_scheduler_task_run.assert_called()
        
        await scheduler.stop()

    @pytest.mark.asyncio
    async def test_overlap_protection(self, scheduler: AsyncScheduler) -> None:
        """Тест защиты от перекрытий."""
        await scheduler.start()
        
        config = TaskConfig(
            name="overlap_task",
            interval_seconds=1,
            priority=TaskPriority.NORMAL,
            max_concurrent=1,
            run_immediately=True,
        )
        
        execution_count = 0
        
        async def long_task() -> None:
            nonlocal execution_count
            execution_count += 1
            await asyncio.sleep(0.5)  # Долгая задача
        
        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()
        
        with patch("src.app.scheduler.scheduler.get_async_session") as mock_session:
            mock_session.return_value.__aenter__.return_value = mock_session_obj
            mock_session.return_value.__aexit__.return_value = None
            
            with patch("src.app.scheduler.scheduler.TaskRepository") as mock_repo_class:
                mock_repo = AsyncMock()
                mock_repo.get_by_name = AsyncMock(return_value=None)
                mock_repo.create = AsyncMock()
                mock_repo.update_status = AsyncMock()
                mock_repo.increment_run_count = AsyncMock()
                mock_repo_class.return_value = mock_repo
                
                await scheduler.schedule_interval(config, long_task)
                
                # Дать задаче время на выполнение
                await asyncio.sleep(0.1)
                
                # Попытаться запустить еще раз (должно быть пропущено из-за overlap)
                await scheduler._execute_task(config, long_task)
                
                # Проверить, что задача выполнилась только один раз
                assert execution_count == 1
        
        await scheduler.stop()

    @pytest.mark.asyncio
    async def test_error_handling(self, scheduler: AsyncScheduler, mock_metrics: MagicMock) -> None:
        """Тест обработки ошибок."""
        await scheduler.start()
        
        config = TaskConfig(
            name="error_task",
            interval_seconds=1,
            priority=TaskPriority.NORMAL,
            run_immediately=True,
        )
        
        async def failing_task() -> None:
            raise ValueError("Test error")
        
        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()
        
        with patch("src.app.scheduler.scheduler.get_async_session") as mock_session:
            mock_session.return_value.__aenter__.return_value = mock_session_obj
            mock_session.return_value.__aexit__.return_value = None
            
            with patch("src.app.scheduler.scheduler.TaskRepository") as mock_repo_class:
                mock_repo = AsyncMock()
                mock_repo.get_by_name = AsyncMock(return_value=None)
                mock_repo.create = AsyncMock()
                mock_repo.update_status = AsyncMock()
                mock_repo.increment_error_count = AsyncMock()
                mock_repo_class.return_value = mock_repo
                
                await scheduler.schedule_interval(config, failing_task)
                
                # Дать задаче время на выполнение и ошибку
                await asyncio.sleep(0.2)
                
                # Проверить, что ошибка была зафиксирована
                mock_metrics.record_scheduler_task_error.assert_called_with("error_task")
                mock_metrics.record_scheduler_task_run.assert_called()
        
        await scheduler.stop()

    @pytest.mark.asyncio
    async def test_cancel_task(self, scheduler: AsyncScheduler) -> None:
        """Тест отмены задачи."""
        await scheduler.start()
        
        config = TaskConfig(
            name="cancel_task",
            interval_seconds=1,
            priority=TaskPriority.NORMAL,
        )
        
        async def task_func() -> None:
            pass
        
        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()
        
        with patch("src.app.scheduler.scheduler.get_async_session") as mock_session:
            mock_session.return_value.__aenter__.return_value = mock_session_obj
            mock_session.return_value.__aexit__.return_value = None
            
            with patch("src.app.scheduler.scheduler.TaskRepository") as mock_repo_class:
                mock_repo = AsyncMock()
                mock_repo.get_by_name = AsyncMock(return_value=None)
                mock_repo.create = AsyncMock()
                mock_repo.disable_task = AsyncMock()
                mock_repo_class.return_value = mock_repo
                
                await scheduler.schedule_interval(config, task_func)
                
                await asyncio.sleep(0.1)  # Дать время на инициализацию
                
                assert "cancel_task" in scheduler._tasks
                
                result = await scheduler.cancel_task("cancel_task")
                assert result is True
                assert "cancel_task" not in scheduler._tasks
        
        await scheduler.stop()

