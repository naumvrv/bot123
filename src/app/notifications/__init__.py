"""
Notification channels module.

Provides abstraction for different notification delivery methods.
"""
from __future__ import annotations

from src.app.notifications.base import NotificationChannel
from src.app.notifications.channel_health import (
    ChannelHealthMonitor,
    ChannelHealthStatus,
)
from src.app.notifications.channel_registry import ChannelRegistry
from src.app.notifications.delivery_service import DeliveryService
from src.app.notifications.factory import (
    create_telegram_channel,
    get_notification_channel,
)
from src.app.notifications.rate_limiter import GlobalRateLimiter
from src.app.notifications.service import (
    NotificationRequest,
    NotificationService,
)
from src.app.notifications.template_engine import TemplateEngine
from src.app.notifications.telegram_channel import TelegramNotificationChannel

__all__ = [
    "NotificationChannel",
    "TelegramNotificationChannel",
    "get_notification_channel",
    "create_telegram_channel",
    "NotificationService",
    "NotificationRequest",
    "DeliveryService",
    "TemplateEngine",
    "GlobalRateLimiter",
    "ChannelHealthMonitor",
    "ChannelHealthStatus",
    "ChannelRegistry",
]
