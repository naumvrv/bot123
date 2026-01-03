"""
Сервис доставки уведомлений с гарантией доставки и retry логикой.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from src.config import get_logger, get_settings
from src.storage import get_async_session
from src.storage.repositories.notification_repo import NotificationRepository

if TYPE_CHECKING:
    from src.app.notifications.channel_health import ChannelHealthMonitor
    from src.app.notifications.channel_registry import ChannelRegistry
    from src.app.notifications.rate_limiter import GlobalRateLimiter
    from src.storage.models import Notification

logger = get_logger(__name__)


class DeliveryService:
    """
    Сервис доставки уведомлений с гарантией доставки.
    
    Обеспечивает:
    - Сохранение уведомлений в БД
    - Retry с exponential backoff
    - Rate limiting
    - Интеграция с каналами доставки
    """

    def __init__(
        self,
        channel_registry: "ChannelRegistry",
        rate_limiter: "GlobalRateLimiter",
        health_monitor: "ChannelHealthMonitor",
    ) -> None:
        """
        Инициализировать сервис доставки.
        
        Args:
            channel_registry: регистр каналов
            rate_limiter: rate limiter
            health_monitor: мониторинг здоровья каналов
        """
        self.channel_registry = channel_registry
        self.rate_limiter = rate_limiter
        self.health_monitor = health_monitor
        self.settings = get_settings()

    async def enqueue(
        self,
        subscription_id: int,
        channel: str,
        message_template: str,
        template_vars: dict,
        rendered_message: str,
        recipient_id: int | str,
        **channel_kwargs,
    ) -> "Notification":
        """
        Добавить уведомление в очередь доставки.
        
        Args:
            subscription_id: ID подписки
            channel: канал доставки
            message_template: имя шаблона
            template_vars: переменные для шаблона (для логирования)
            rendered_message: отрендеренное сообщение
            recipient_id: ID получателя (для канала)
            **channel_kwargs: дополнительные параметры для канала (keyboard и т.д.)
            
        Returns:
            Созданное уведомление
        """
        # Сохраняем дополнительные параметры канала и отрендеренное сообщение
        template_vars_with_extras = {
            **template_vars,
            "_recipient_id": recipient_id,
            "_rendered_message": rendered_message,
            "_channel_kwargs": channel_kwargs,
        }
        
        async with get_async_session() as session:
            repo = NotificationRepository(session)
            notification = await repo.create(
                subscription_id=subscription_id,
                channel=channel,
                message_template=message_template,
                template_vars=template_vars_with_extras,
                status="pending",
            )
            # Commit выполняется автоматически в get_async_session()
            logger.debug(f"Notification {notification.id} enqueued for delivery")
            return notification

    async def send_with_retry(self, notification: "Notification") -> bool:
        """
        Отправить уведомление с retry логикой.
        
        Args:
            notification: уведомление для отправки
            
        Returns:
            True, если отправлено успешно, False если не удалось после всех попыток
        """
        # Проверяем лимит попыток
        if notification.attempts >= self.settings.notification_retry_max_attempts:
            logger.warning(
                f"Notification {notification.id} exceeded max attempts "
                f"({notification.attempts})"
            )
            async with get_async_session() as session:
                repo = NotificationRepository(session)
                await repo.mark_failed(
                    notification.id,
                    error_message="Max retry attempts exceeded",
                    next_retry_at=None,
                )
                # Commit выполняется автоматически в get_async_session()
            return False

        # Получаем канал
        channel = self.channel_registry.get(notification.channel)
        if not channel:
            logger.error(f"Channel {notification.channel} not found for notification {notification.id}")
            async with get_async_session() as session:
                repo = NotificationRepository(session)
                await repo.mark_failed(
                    notification.id,
                    error_message=f"Channel {notification.channel} not found",
                    next_retry_at=None,
                )
                # Commit выполняется автоматически в get_async_session()
            return False

        # Проверяем rate limit
        can_send = await self.rate_limiter.check_limit(
            notification.subscription_id,
            notification.channel,
        )
        if not can_send:
            logger.debug(
                f"Notification {notification.id} rate limited, will retry later"
            )
            # Устанавливаем retry через 1 минуту
            next_retry = datetime.now(UTC).replace(tzinfo=None) + timedelta(minutes=1)
            async with get_async_session() as session:
                repo = NotificationRepository(session)
                await repo.mark_retrying(notification.id, next_retry)
                # Commit выполняется автоматически в get_async_session()
            return False

        # Отправляем уведомление
        try:
            # Получаем данные из template_vars
            recipient_id = notification.template_vars.get("_recipient_id")
            rendered_message = notification.template_vars.get("_rendered_message", "")
            channel_kwargs = notification.template_vars.get("_channel_kwargs", {})
            
            if not recipient_id or not rendered_message:
                raise ValueError("Missing recipient_id or rendered_message in notification")
            
            # Для Telegram recipient_id должен быть tg_user_id
            success = await channel.send(
                recipient_id=recipient_id,
                message=rendered_message,
                **channel_kwargs,
            )

            if success:
                # Записываем успех
                await self.rate_limiter.record_send(
                    notification.subscription_id,
                    notification.channel,
                )
                
                # Записываем успех в health monitor
                self.health_monitor.record_success(notification.channel)
                
                async with get_async_session() as session:
                    repo = NotificationRepository(session)
                    await repo.mark_sent(notification.id)
                    # Commit выполняется автоматически в get_async_session()
                logger.debug(f"Notification {notification.id} sent successfully")
                return True
            else:
                # Канал вернул False - ошибка отправки
                raise Exception("Channel returned False")

        except Exception as e:
            error_message = str(e)
            logger.warning(f"Failed to send notification {notification.id}: {error_message}")

            # Записываем ошибку в health monitor
            self.health_monitor.record_failure(notification.channel, error_message)

            # Вычисляем следующую попытку с exponential backoff
            attempt = notification.attempts + 1
            delay = min(
                self.settings.notification_retry_base_delay_s * (2 ** (attempt - 1)),
                self.settings.notification_retry_max_delay_s,
            )
            next_retry = datetime.now(UTC).replace(tzinfo=None) + timedelta(seconds=delay)

            async with get_async_session() as session:
                repo = NotificationRepository(session)
                await repo.mark_failed(
                    notification.id,
                    error_message=error_message,
                    next_retry_at=next_retry,
                )
                # Commit выполняется автоматически в get_async_session()

            return False

    async def process_queue(self, limit: int | None = None) -> int:
        """
        Обработать очередь уведомлений.
        
        Args:
            limit: максимальное количество уведомлений для обработки (None = batch_size из настроек)
            
        Returns:
            Количество обработанных уведомлений
        """
        if limit is None:
            limit = self.settings.notification_batch_size

        processed = 0

        # Обрабатываем pending уведомления
        async with get_async_session() as session:
            repo = NotificationRepository(session)
            pending = await repo.get_pending(limit=limit)
            
            for notification in pending:
                success = await self.send_with_retry(notification)
                if success:
                    processed += 1

        # Обрабатываем retry уведомления
        async with get_async_session() as session:
            repo = NotificationRepository(session)
            retryable = await repo.get_retryable(limit=limit - processed)
            
            for notification in retryable:
                success = await self.send_with_retry(notification)
                if success:
                    processed += 1

        return processed
