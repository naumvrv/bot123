"""
Централизованный rate limiter для уведомлений.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any

from src.config import get_logger, get_settings

logger = get_logger(__name__)


class GlobalRateLimiter:
    """
    Глобальный rate limiter для уведомлений.
    
    Поддерживает window-based rate limiting с поддержкой Redis или in-memory хранилища.
    """

    def __init__(self) -> None:
        """Инициализировать rate limiter."""
        self.settings = get_settings()
        # In-memory хранилище: (subscription_id, channel) -> list[timestamp]
        self._counts: dict[tuple[int, str], list[datetime]] = defaultdict(list)
        # Поддержка Redis (опционально, для будущего расширения)
        self._redis_client: Any = None

    async def check_limit(
        self,
        subscription_id: int,
        channel: str,
        rate_limit_per_minute: int | None = None,
    ) -> bool:
        """
        Проверить, можно ли отправить уведомление.
        
        Args:
            subscription_id: ID подписки
            channel: канал доставки
            rate_limit_per_minute: лимит для этой подписки (если None - используется глобальный)
            
        Returns:
            True, если можно отправить, False если лимит превышен
        """
        limit = rate_limit_per_minute or self.settings.max_notifications_per_minute
        key = (subscription_id, channel)
        now = datetime.now(UTC).replace(tzinfo=None)
        cutoff = now - timedelta(minutes=1)

        # Очищаем старые записи
        timestamps = self._counts[key]
        timestamps[:] = [ts for ts in timestamps if ts > cutoff]

        # Проверяем лимит
        return len(timestamps) < limit

    async def record_send(
        self,
        subscription_id: int,
        channel: str,
    ) -> None:
        """
        Записать отправку уведомления.
        
        Args:
            subscription_id: ID подписки
            channel: канал доставки
        """
        key = (subscription_id, channel)
        now = datetime.now(UTC).replace(tzinfo=None)
        self._counts[key].append(now)

    async def get_count(
        self,
        subscription_id: int,
        channel: str,
    ) -> int:
        """
        Получить количество отправленных уведомлений за последнюю минуту.
        
        Args:
            subscription_id: ID подписки
            channel: канал доставки
            
        Returns:
            Количество отправок за последнюю минуту
        """
        key = (subscription_id, channel)
        now = datetime.now(UTC).replace(tzinfo=None)
        cutoff = now - timedelta(minutes=1)

        timestamps = self._counts[key]
        timestamps[:] = [ts for ts in timestamps if ts > cutoff]

        return len(timestamps)

    def cleanup_old_entries(self) -> None:
        """
        Очистить старые записи (вызывается периодически).
        
        Удаляет записи старше 1 минуты.
        """
        now = datetime.now(UTC).replace(tzinfo=None)
        cutoff = now - timedelta(minutes=1)

        keys_to_remove = []
        for key, timestamps in self._counts.items():
            timestamps[:] = [ts for ts in timestamps if ts > cutoff]
            if not timestamps:
                keys_to_remove.append(key)

        for key in keys_to_remove:
            del self._counts[key]




