"""
Idempotency Manager для Telegram handlers.

Обеспечивает идемпотентность команд через кэширование результатов по update_id.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any

from src.config import get_logger

logger = get_logger(__name__)

# TTL для кэша результатов (5 минут)
RESULT_CACHE_TTL_SECONDS = 300


class IdempotencyManager:
    """
    Менеджер идемпотентности команд.
    
    Кэширует результаты выполнения команд по request_id (update_id)
    для предотвращения повторного выполнения при дублировании апдейтов.
    """

    def __init__(self, ttl_seconds: int = RESULT_CACHE_TTL_SECONDS) -> None:
        """
        Инициализировать менеджер.
        
        Args:
            ttl_seconds: время жизни кэша результатов
        """
        self._cache: dict[tuple[int, str], tuple[Any, datetime]] = {}
        self._ttl = ttl_seconds

    def check_request(self, user_id: int, request_id: str) -> bool:
        """
        Проверить, был ли запрос уже обработан.
        
        Args:
            user_id: ID пользователя
            request_id: уникальный ID запроса (обычно update_id)
            
        Returns:
            True если запрос уже обработан, False если новый
        """
        key = (user_id, request_id)
        
        if key in self._cache:
            result, cached_at = self._cache[key]
            
            # Проверить, не истек ли кэш
            if datetime.now(UTC).replace(tzinfo=None) - cached_at < timedelta(seconds=self._ttl):
                return True
            else:
                # Удалить истекший кэш
                del self._cache[key]
        
        return False

    def get_result(self, user_id: int, request_id: str) -> Any | None:
        """
        Получить кэшированный результат запроса.
        
        Args:
            user_id: ID пользователя
            request_id: уникальный ID запроса
            
        Returns:
            Кэшированный результат или None
        """
        key = (user_id, request_id)
        
        if key in self._cache:
            result, cached_at = self._cache[key]
            
            # Проверить, не истек ли кэш
            if datetime.now(UTC).replace(tzinfo=None) - cached_at < timedelta(seconds=self._ttl):
                logger.debug(f"Returning cached result for request {request_id} (user {user_id})")
                return result
            else:
                # Удалить истекший кэш
                del self._cache[key]
        
        return None

    def mark_processed(self, user_id: int, request_id: str, result: Any) -> None:
        """
        Пометить запрос как обработанный и сохранить результат.
        
        Args:
            user_id: ID пользователя
            request_id: уникальный ID запроса
            result: результат выполнения
        """
        key = (user_id, request_id)
        self._cache[key] = (result, datetime.now(UTC).replace(tzinfo=None))
        logger.debug(f"Cached result for request {request_id} (user {user_id})")

    def clear_cache(self, user_id: int | None = None) -> int:
        """
        Очистить кэш.
        
        Args:
            user_id: ID пользователя (если None - очистить весь кэш)
            
        Returns:
            Количество удаленных записей
        """
        if user_id is None:
            count = len(self._cache)
            self._cache.clear()
            return count
        
        # Удалить записи для конкретного пользователя
        keys_to_remove = [key for key in self._cache.keys() if key[0] == user_id]
        for key in keys_to_remove:
            del self._cache[key]
        
        return len(keys_to_remove)

    def cleanup_expired(self) -> int:
        """
        Очистить истекшие записи кэша.
        
        Returns:
            Количество удаленных записей
        """
        now = datetime.now(UTC).replace(tzinfo=None)
        expired_keys = [
            key
            for key, (_, cached_at) in self._cache.items()
            if now - cached_at >= timedelta(seconds=self._ttl)
        ]
        
        for key in expired_keys:
            del self._cache[key]
        
        return len(expired_keys)




