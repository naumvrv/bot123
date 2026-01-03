"""
Скрипт миграции для создания записей scheduled_tasks в БД.

Создает записи для всех задач приложения с текущими настройками и приоритетами.
"""
import asyncio
from datetime import UTC, datetime, timedelta

from src.app.scheduler.task_config import get_app_task_configs
from src.config import get_logger, get_settings, setup_logging
from src.storage.database import get_async_session
from src.storage.repositories.task_repo import TaskRepository

logger = get_logger(__name__)


async def migrate_tasks() -> None:
    """Создать записи для всех задач приложения."""
    settings = get_settings()
    setup_logging(settings)
    
    logger.info("Starting scheduled tasks migration...")
    
    async with get_async_session() as session:
        task_repo = TaskRepository(session)
        
        # Получить конфигурации всех задач
        task_configs = get_app_task_configs()
        
        created_count = 0
        updated_count = 0
        
        for config in task_configs:
            try:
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
                        await task_repo.update_config(existing.id, config.extra_config)
                    updated_count += 1
                    logger.info(f"Updated task: {config.name}")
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
                    created_count += 1
                    logger.info(f"Created task: {config.name} (priority={config.priority.name}, interval={config.interval_seconds}s)")
            
            except Exception as e:
                logger.error(f"Error migrating task '{config.name}': {e}", exc_info=True)
        
        await session.commit()
        
        logger.info(
            f"Migration completed: {created_count} created, {updated_count} updated, "
            f"{len(task_configs)} total tasks"
        )


async def main() -> None:
    """Главная функция."""
    try:
        await migrate_tasks()
    except Exception as e:
        logger.error(f"Migration failed: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    asyncio.run(main())


