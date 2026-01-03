"""
Background worker для обработки очереди уведомлений.
"""
from __future__ import annotations

from src.app.notifications.delivery_service import DeliveryService
from src.config import get_logger

logger = get_logger(__name__)


async def process_notification_queue_task(delivery_service: DeliveryService) -> None:
    """
    Задача для обработки очереди уведомлений.
    
    Args:
        delivery_service: сервис доставки уведомлений
    """
    try:
        processed = await delivery_service.process_queue()
        if processed > 0:
            logger.debug(f"Processed {processed} notifications")
    except Exception as e:
        logger.error(f"Error processing notification queue: {e}", exc_info=True)
        # Записываем ошибку в health monitor через delivery_service
        delivery_service.health_monitor.record_failure("system", f"Queue processing error: {e}")
