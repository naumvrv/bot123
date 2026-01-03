"""
Хранилище состояний пользователей.

In-memory хранилище с опциональной поддержкой Redis.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from src.config import get_logger

logger = get_logger(__name__)


@dataclass
class UserState:
    """Состояние пользователя."""

    user_id: int
    current_state: str
    context: dict[str, Any]
    last_activity: datetime
    expires_at: datetime | None = None

    def is_expired(self) -> bool:
        """Проверить, истекло ли состояние."""
        if self.expires_at is None:
            return False
        return datetime.now(UTC).replace(tzinfo=None) > self.expires_at


class StateStore:
    """
    Хранилище состояний пользователей.
    
    In-memory реализация с автоматической очисткой устаревших состояний.
    """

    def __init__(self, default_ttl_seconds: int = 3600) -> None:
        """
        Инициализировать хранилище.
        
        Args:
            default_ttl_seconds: время жизни состояния по умолчанию (1 час)
        """
        self._states: dict[int, UserState] = {}
        self._default_ttl = default_ttl_seconds

    def get_state(self, user_id: int) -> UserState | None:
        """
        Получить состояние пользователя.
        
        Args:
            user_id: ID пользователя
            
        Returns:
            Состояние пользователя или None
        """
        state = self._states.get(user_id)
        
        if state and state.is_expired():
            # Удалить истекшее состояние
            del self._states[user_id]
            return None
        
        return state

    def set_state(
        self,
        user_id: int,
        state: str,
        context: dict[str, Any] | None = None,
        ttl_seconds: int | None = None,
    ) -> None:
        """
        Установить состояние пользователя.
        
        Args:
            user_id: ID пользователя
            state: новое состояние
            context: контекст состояния
            ttl_seconds: время жизни состояния (None = использовать default)
        """
        now = datetime.now(UTC).replace(tzinfo=None)
        ttl = ttl_seconds or self._default_ttl
        expires_at = now + timedelta(seconds=ttl) if ttl > 0 else None
        
        self._states[user_id] = UserState(
            user_id=user_id,
            current_state=state,
            context=context or {},
            last_activity=now,
            expires_at=expires_at,
        )

    def update_context(self, user_id: int, context_updates: dict[str, Any]) -> None:
        """
        Обновить контекст состояния.
        
        Args:
            user_id: ID пользователя
            context_updates: обновления контекста
        """
        state = self.get_state(user_id)
        if state:
            state.context.update(context_updates)
            state.last_activity = datetime.now(UTC).replace(tzinfo=None)

    def clear_state(self, user_id: int) -> None:
        """
        Очистить состояние пользователя.
        
        Args:
            user_id: ID пользователя
        """
        self._states.pop(user_id, None)

    def cleanup_expired(self) -> int:
        """
        Очистить истекшие состояния.
        
        Returns:
            Количество удаленных состояний
        """
        now = datetime.now(UTC).replace(tzinfo=None)
        expired_users = [
            user_id
            for user_id, state in self._states.items()
            if state.is_expired()
        ]
        
        for user_id in expired_users:
            del self._states[user_id]
        
        return len(expired_users)

    def get_all_states(self) -> dict[int, UserState]:
        """Получить все состояния (для отладки)."""
        # Очистить истекшие перед возвратом
        self.cleanup_expired()
        return dict(self._states)

