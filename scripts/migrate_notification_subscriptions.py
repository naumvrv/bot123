"""
Скрипт миграции для создания подписок на уведомления для существующих пользователей.

Создаёт подписки по умолчанию для всех существующих пользователей.
"""
import asyncio
import sys
from pathlib import Path

# Добавляем корневую директорию проекта в путь
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.config import get_logger
from src.storage import get_async_session
from src.storage.repositories.notification_subscription_repo import (
    NotificationSubscriptionRepository,
)
from src.storage.repositories.user_repo import UserRepository

logger = get_logger(__name__)


async def migrate_subscriptions() -> None:
    """Создать подписки для всех существующих пользователей."""
    async with get_async_session() as session:
        from sqlalchemy import select
        from src.storage.models import User
        
        user_repo = UserRepository(session)
        subscription_repo = NotificationSubscriptionRepository(session)
        
        # Получаем всех активных пользователей
        stmt = select(User).where(User.is_active == True)
        result = await session.execute(stmt)
        users = result.scalars().all()
        
        logger.info(f"Found {len(users)} active users")
        
        # Типы событий для создания подписок
        event_types = ["new_signal", "signal_cancelled", "signal_updated"]
        channel = "telegram"
        
        created_count = 0
        skipped_count = 0
        
        for user in users:
            for event_type in event_types:
                # Проверяем, существует ли уже подписка
                existing = await subscription_repo.get_by_user(
                    user_id=user.id,
                    event_type=event_type,
                    channel=channel,
                )
                
                if existing:
                    skipped_count += 1
                    continue
                
                # Создаём подписку
                await subscription_repo.create(
                    user_id=user.id,
                    event_type=event_type,
                    channel=channel,
                    is_enabled=True,
                    rate_limit_per_minute=None,  # Используем глобальный лимит
                    preferences={},
                )
                created_count += 1
        
        await session.commit()
        
        logger.info(
            f"Migration complete: created {created_count} subscriptions, "
            f"skipped {skipped_count} existing"
        )


async def main() -> None:
    """Точка входа."""
    try:
        await migrate_subscriptions()
        logger.info("Migration completed successfully")
    except Exception as e:
        logger.error(f"Migration failed: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())

