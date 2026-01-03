"""
Telegram notification channel implementation.
"""
from __future__ import annotations

from typing import Any

from telegram import Bot, InlineKeyboardMarkup, ReplyKeyboardMarkup
from telegram.constants import ParseMode
from telegram.error import TelegramError

from src.app.notifications.base import NotificationChannel
from src.config import get_logger

logger = get_logger(__name__)


class TelegramNotificationChannel:
    """
    Telegram notification channel implementation.
    
    Wraps telegram.Bot for sending messages.
    """
    
    def __init__(self, bot: Bot) -> None:
        """
        Initialize channel with a Telegram bot instance.
        
        Args:
            bot: telegram.Bot instance
        """
        self._bot = bot
    
    @property
    def channel_name(self) -> str:
        """Return channel name."""
        return "telegram"
    
    async def send(
        self,
        recipient_id: int | str,
        message: str,
        **kwargs: Any,
    ) -> bool:
        """
        Send message via Telegram.
        
        Args:
            recipient_id: Telegram chat/user ID
            message: Message text (supports HTML/Markdown)
            **kwargs: Additional options:
                - keyboard: InlineKeyboardMarkup or ReplyKeyboardMarkup
                - parse_mode: ParseMode (default: HTML)
                - disable_notification: bool
                - disable_web_page_preview: bool
                
        Returns:
            True if sent successfully
        """
        try:
            chat_id = int(recipient_id)
            keyboard = kwargs.get("keyboard")
            parse_mode = kwargs.get("parse_mode", ParseMode.HTML)
            disable_notification = kwargs.get("disable_notification", False)
            disable_web_page_preview = kwargs.get("disable_web_page_preview", True)
            
            await self._bot.send_message(
                chat_id=chat_id,
                text=message,
                reply_markup=keyboard,
                parse_mode=parse_mode,
                disable_notification=disable_notification,
                disable_web_page_preview=disable_web_page_preview,
            )
            
            logger.debug(f"Sent Telegram message to {chat_id}")
            return True
            
        except TelegramError as e:
            logger.error(f"Failed to send Telegram message to {recipient_id}: {e}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error sending Telegram message: {e}")
            return False
    
    async def is_available(self) -> bool:
        """Check if Telegram bot is available."""
        try:
            me = await self._bot.get_me()
            return me is not None
        except Exception as e:
            logger.warning(f"Telegram channel unavailable: {e}")
            return False
    
    async def send_with_keyboard(
        self,
        recipient_id: int,
        message: str,
        keyboard: InlineKeyboardMarkup | ReplyKeyboardMarkup,
    ) -> bool:
        """
        Convenience method for sending message with keyboard.
        
        Args:
            recipient_id: Telegram user ID
            message: Message text
            keyboard: Keyboard markup
            
        Returns:
            True if sent
        """
        return await self.send(
            recipient_id=recipient_id,
            message=message,
            keyboard=keyboard,
        )


# Type alias for backward compatibility
TelegramChannel = TelegramNotificationChannel

