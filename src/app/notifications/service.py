"""
Сервис уведомлений (заменяет UserNotifier).

Не знает о структуре сигналов, работает только с событиями и шаблонами.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from src.config import get_logger
from src.storage import get_async_session
from src.storage.repositories.notification_repo import NotificationRepository
from src.storage.repositories.notification_subscription_repo import (
    NotificationSubscriptionRepository,
)

if TYPE_CHECKING:
    from src.app.notifications.channel_registry import ChannelRegistry
    from src.app.notifications.delivery_service import DeliveryService
    from src.app.notifications.template_engine import TemplateEngine

logger = get_logger(__name__)


@dataclass
class NotificationRequest:
    """Запрос на отправку уведомления."""

    event_type: str
    recipient_id: int  # subscription_id или user_id
    template_vars: dict
    channel: str | None = None  # Если None - используется канал из подписки
    channel_kwargs: dict[str, Any] | None = None  # Дополнительные параметры для канала (keyboard и т.д.)


class NotificationService:
    """
    Сервис отправки уведомлений.
    
    Не знает о бизнес-логике сигналов, работает только с событиями и шаблонами.
    """

    def __init__(
        self,
        delivery_service: "DeliveryService",
        template_engine: "TemplateEngine",
        channel_registry: "ChannelRegistry",
        concurrency_limit: int = 5,
    ) -> None:
        """
        Инициализировать сервис уведомлений.
        
        Args:
            delivery_service: сервис доставки
            template_engine: движок шаблонов
            channel_registry: регистр каналов
            concurrency_limit: лимит параллельных отправок
        """
        self.delivery_service = delivery_service
        self.template_engine = template_engine
        self.channel_registry = channel_registry
        self.concurrency_limit = concurrency_limit
        self._semaphore = asyncio.Semaphore(concurrency_limit)

    async def send_notification(
        self,
        event_type: str,
        recipient_id: int,
        template_vars: dict,
        channel: str | None = None,
        **channel_kwargs,
    ) -> None:
        """
        Отправить уведомление.
        
        Args:
            event_type: тип события (new_signal, signal_cancelled, etc.)
            recipient_id: ID получателя (subscription_id или user_id)
            template_vars: переменные для шаблона
            channel: канал доставки (если None - используется из подписки)
            **channel_kwargs: дополнительные параметры для канала
        """
        # Определяем имя шаблона
        template_name = self._get_template_name(event_type)
        
        # Получаем подписку и канал
        async with get_async_session() as session:
            subscription_repo = NotificationSubscriptionRepository(session)
            
            # Пытаемся найти подписку
            # Сначала пытаемся как subscription_id
            subscription = await subscription_repo.get_by_id(recipient_id)
            
            # Если не найдена, пытаемся как user_id
            if not subscription:
                subscriptions = await subscription_repo.get_active_subscriptions(
                    event_type=event_type,
                    user_id=recipient_id,
                    channel=channel,
                )
                if subscriptions:
                    subscription = subscriptions[0]
                else:
                    logger.warning(
                        f"No active subscription found for event_type={event_type}, "
                        f"recipient_id={recipient_id}, channel={channel}"
                    )
                    return
            
            # Используем канал из подписки, если не указан явно
            delivery_channel = channel or subscription.channel
            
            # Получаем recipient_id для канала (tg_user_id для Telegram)
            recipient_user_id = subscription.user.tg_user_id
            
            # Рендерим шаблон
            rendered_message = self.template_engine.render(template_name, template_vars)
            
            # Добавляем в очередь доставки
            await self.delivery_service.enqueue(
                subscription_id=subscription.id,
                channel=delivery_channel,
                message_template=template_name,
                template_vars=template_vars,
                rendered_message=rendered_message,
                recipient_id=recipient_user_id,
                **channel_kwargs,
            )

    async def send_bulk(self, requests: list[NotificationRequest]) -> None:
        """
        Отправить несколько уведомлений параллельно.
        
        Args:
            requests: список запросов на отправку
        """
        # Группируем по каналам для оптимизации
        tasks = []
        for req in requests:
            task = self._send_with_semaphore(req)
            tasks.append(task)
        
        # Выполняем параллельно с ограничением concurrency
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _send_with_semaphore(self, request: NotificationRequest) -> None:
        """
        Отправить уведомление с использованием семафора.
        
        Args:
            request: запрос на отправку
        """
        async with self._semaphore:
            try:
                channel_kwargs = request.channel_kwargs or {}
                await self.send_notification(
                    event_type=request.event_type,
                    recipient_id=request.recipient_id,
                    template_vars=request.template_vars,
                    channel=request.channel,
                    **channel_kwargs,
                )
            except Exception as e:
                logger.error(f"Error sending notification: {e}", exc_info=True)

    def _get_template_name(self, event_type: str) -> str:
        """
        Получить имя шаблона для типа события.
        
        Args:
            event_type: тип события
            
        Returns:
            Имя шаблона
        """
        template_map = {
            "new_signal": "signals/new_signal.md",
            "signal_cancelled": "signals/signal_cancelled.md",
            "signal_updated": "signals/signal_updated.md",
        }
        
        template_name = template_map.get(event_type)
        if not template_name:
            logger.warning(f"Unknown event_type: {event_type}, using default template")
            return "signals/new_signal.md"
        
        return template_name

