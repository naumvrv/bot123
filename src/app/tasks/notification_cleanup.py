"""
Background worker для очистки старых уведомлений.
"""
from __future__ import annotations

from src.config import get_logger, get_settings
from src.storage import get_async_session
from src.storage.repositories.notification_repo import NotificationRepository

logger = get_logger(__name__)


async def cleanup_old_notifications_task() -> None:
    """Задача для удаления старых доставленных уведомлений."""
    try:
        settings = get_settings()
        async with get_async_session() as session:
            repo = NotificationRepository(session)
            deleted_count = await repo.cleanup_old_notifications(
                days=settings.notification_cleanup_days,
                status="sent",
            )
            # Commit выполняется автоматически в get_async_session()
            
            if deleted_count > 0:
                logger.info(f"Cleaned up {deleted_count} old notifications")
    except Exception as e:
        logger.error(f"Error cleaning up old notifications: {e}", exc_info=True)


