"""
Rate Limiter для команд Telegram.

Многоуровневая система лимитов для защиты от flood/spam.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any

from src.config import get_logger

logger = get_logger(__name__)


class CommandRateLimiter:
    """
    Rate limiter для команд Telegram.
    
    Многоуровневая система:
    - Базовый лимит для всех команд
    - Дополнительные ограничения для тяжелых операций
    - Sliding window для подсчета
    """

    # Базовые лимиты (команд в минуту)
    BASE_LIMIT = 30  # Базовый лимит для всех команд
    
    # Лимиты для тяжелых операций
    SCAN_LIMIT = 2   # Сканирований в минуту
    SETTINGS_LIMIT = 10  # Изменений настроек в минуту
    
    # Лимиты для других команд
    COMMAND_LIMITS: dict[str, int] = {
        "scan": SCAN_LIMIT,
        "scan_pair": SCAN_LIMIT,
        "settings": SETTINGS_LIMIT,
        "mode": SETTINGS_LIMIT,
    }

    def __init__(self) -> None:
        """Инициализировать rate limiter."""
        # Хранилище: (user_id, command) -> list[timestamp]
        self._command_timestamps: dict[tuple[int, str], list[datetime]] = defaultdict(list)
        self._base_timestamps: dict[int, list[datetime]] = defaultdict(list)

    def check_limit(self, user_id: int, command: str) -> bool:
        """
        Проверить, можно ли выполнить команду.
        
        Args:
            user_id: ID пользователя
            command: имя команды
            
        Returns:
            True если можно выполнить, False если лимит превышен
        """
        now = datetime.now(UTC).replace(tzinfo=None)
        cutoff = now - timedelta(minutes=1)
        
        # Проверка базового лимита
        base_timestamps = self._base_timestamps[user_id]
        base_timestamps[:] = [ts for ts in base_timestamps if ts > cutoff]
        
        if len(base_timestamps) >= self.BASE_LIMIT:
            logger.warning(f"Base rate limit exceeded for user {user_id}: {len(base_timestamps)} commands in last minute")
            return False
        
        # Проверка лимита для конкретной команды
        command_limit = self.COMMAND_LIMITS.get(command, self.BASE_LIMIT)
        
        if command_limit < self.BASE_LIMIT:
            # Для тяжелых операций проверяем отдельный лимит
            key = (user_id, command)
            command_timestamps = self._command_timestamps[key]
            command_timestamps[:] = [ts for ts in command_timestamps if ts > cutoff]
            
            if len(command_timestamps) >= command_limit:
                logger.warning(
                    f"Command rate limit exceeded for user {user_id}, command {command}: "
                    f"{len(command_timestamps)}/{command_limit} in last minute"
                )
                return False
        
        return True

    def record_command(self, user_id: int, command: str) -> None:
        """
        Записать выполнение команды.
        
        Args:
            user_id: ID пользователя
            command: имя команды
        """
        now = datetime.now(UTC).replace(tzinfo=None)
        
        # Записать в базовый счетчик
        self._base_timestamps[user_id].append(now)
        
        # Записать в счетчик команды (если есть отдельный лимит)
        if command in self.COMMAND_LIMITS:
            key = (user_id, command)
            self._command_timestamps[key].append(now)

    def get_remaining(self, user_id: int, command: str) -> int:
        """
        Получить количество оставшихся команд.
        
        Args:
            user_id: ID пользователя
            command: имя команды
            
        Returns:
            Количество оставшихся команд
        """
        now = datetime.now(UTC).replace(tzinfo=None)
        cutoff = now - timedelta(minutes=1)
        
        # Проверить базовый лимит
        base_timestamps = self._base_timestamps[user_id]
        base_timestamps[:] = [ts for ts in base_timestamps if ts > cutoff]
        base_remaining = self.BASE_LIMIT - len(base_timestamps)
        
        # Проверить лимит команды
        command_limit = self.COMMAND_LIMITS.get(command, self.BASE_LIMIT)
        
        if command_limit < self.BASE_LIMIT:
            key = (user_id, command)
            command_timestamps = self._command_timestamps[key]
            command_timestamps[:] = [ts for ts in command_timestamps if ts > cutoff]
            command_remaining = command_limit - len(command_timestamps)
            
            # Вернуть минимум из двух
            return min(base_remaining, command_remaining)
        
        return base_remaining

    def cleanup_old_records(self) -> int:
        """
        Очистить старые записи (старше 1 минуты).
        
        Returns:
            Количество удаленных записей
        """
        now = datetime.now(UTC).replace(tzinfo=None)
        cutoff = now - timedelta(minutes=1)
        
        removed = 0
        
        # Очистить базовые счетчики
        for user_id in list(self._base_timestamps.keys()):
            old_len = len(self._base_timestamps[user_id])
            self._base_timestamps[user_id] = [
                ts for ts in self._base_timestamps[user_id] if ts > cutoff
            ]
            removed += old_len - len(self._base_timestamps[user_id])
            
            # Удалить пустые списки
            if not self._base_timestamps[user_id]:
                del self._base_timestamps[user_id]
        
        # Очистить счетчики команд
        for key in list(self._command_timestamps.keys()):
            old_len = len(self._command_timestamps[key])
            self._command_timestamps[key] = [
                ts for ts in self._command_timestamps[key] if ts > cutoff
            ]
            removed += old_len - len(self._command_timestamps[key])
            
            # Удалить пустые списки
            if not self._command_timestamps[key]:
                del self._command_timestamps[key]
        
        return removed




