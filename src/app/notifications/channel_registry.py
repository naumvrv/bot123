"""
Регистр каналов доставки уведомлений.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from src.config import get_logger

if TYPE_CHECKING:
    from src.app.notifications.base import NotificationChannel

logger = get_logger(__name__)


class ChannelRegistry:
    """
    Регистр каналов доставки уведомлений.
    
    Управляет регистрацией и доступом к каналам.
    """

    def __init__(self) -> None:
        """Инициализировать регистр."""
        self._channels: dict[str, "NotificationChannel"] = {}

    def register(self, name: str, channel: "NotificationChannel") -> None:
        """
        Зарегистрировать канал.
        
        Args:
            name: имя канала (например, "telegram")
            channel: реализация канала
        """
        if name in self._channels:
            logger.warning(f"Channel {name} is already registered, overwriting")
        
        self._channels[name] = channel
        logger.info(f"Registered notification channel: {name}")

    def get(self, name: str) -> "NotificationChannel | None":
        """
        Получить канал по имени.
        
        Args:
            name: имя канала
            
        Returns:
            Канал или None, если не найден
        """
        return self._channels.get(name)

    def get_all(self) -> dict[str, "NotificationChannel"]:
        """
        Получить все зарегистрированные каналы.
        
        Returns:
            Словарь {name: channel}
        """
        return self._channels.copy()

    def unregister(self, name: str) -> bool:
        """
        Отменить регистрацию канала.
        
        Args:
            name: имя канала
            
        Returns:
            True, если канал был удалён, False если не найден
        """
        if name in self._channels:
            del self._channels[name]
            logger.info(f"Unregistered notification channel: {name}")
            return True
        return False

    async def check_all_available(self) -> dict[str, bool]:
        """
        Проверить доступность всех каналов.
        
        Returns:
            Словарь {channel_name: is_available}
        """
        results = {}
        for name, channel in self._channels.items():
            try:
                is_available = await channel.is_available()
                results[name] = is_available
            except Exception as e:
                logger.error(f"Error checking availability of channel {name}: {e}")
                results[name] = False
        return results

    async def is_any_channel_available(self) -> bool:
        """
        Проверить, доступен ли хотя бы один канал.
        
        Returns:
            True, если хотя бы один канал доступен
        """
        availability = await self.check_all_available()
        return any(availability.values())




