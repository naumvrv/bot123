"""
Notification channel factory.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from src.app.notifications.base import NotificationChannel
from src.config import get_logger

if TYPE_CHECKING:
    from telegram import Bot

logger = get_logger(__name__)


def get_notification_channel(
    channel_type: str = "telegram",
    **kwargs,
) -> NotificationChannel:
    """
    Get notification channel by type.
    
    Args:
        channel_type: Channel type ('telegram', 'email', etc.)
        **kwargs: Channel-specific configuration
        
    Returns:
        NotificationChannel implementation
        
    Raises:
        ValueError: If channel type is unknown
    """
    if channel_type == "telegram":
        from src.app.notifications.telegram_channel import TelegramNotificationChannel
        
        bot = kwargs.get("bot")
        if bot is None:
            raise ValueError("Telegram channel requires 'bot' parameter")
        
        return TelegramNotificationChannel(bot)
    
    raise ValueError(f"Unknown notification channel type: {channel_type}")


def create_telegram_channel(bot: "Bot") -> NotificationChannel:
    """
    Create Telegram notification channel.
    
    Args:
        bot: telegram.Bot instance
        
    Returns:
        TelegramNotificationChannel
    """
    return get_notification_channel("telegram", bot=bot)

