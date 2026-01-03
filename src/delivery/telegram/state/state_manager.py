"""
Менеджер состояний пользователей.

Высокоуровневый интерфейс для работы с состояниями.
"""
from __future__ import annotations

from typing import Any

from src.config import get_logger
from src.delivery.telegram.state.state_machine import StateMachine
from src.delivery.telegram.state.state_store import StateStore, UserState

logger = get_logger(__name__)


class StateManager:
    """
    Менеджер состояний пользователей.
    
    Предоставляет удобный интерфейс для работы с состояниями.
    """

    def __init__(self, state_machine: StateMachine | None = None) -> None:
        """
        Инициализировать менеджер.
        
        Args:
            state_machine: state machine (создается новая если None)
        """
        self._machine = state_machine or StateMachine()

    def get_state(self, user_id: int) -> UserState | None:
        """
        Получить состояние пользователя.
        
        Args:
            user_id: ID пользователя
            
        Returns:
            Состояние пользователя или None
        """
        return self._machine.get_state(user_id)

    def transition(self, user_id: int, event: str, data: dict[str, Any] | None = None) -> UserState:
        """
        Выполнить переход состояния.
        
        Args:
            user_id: ID пользователя
            event: событие для перехода
            data: дополнительные данные
            
        Returns:
            Новое состояние
        """
        return self._machine.transition(user_id, event, data)

    def clear_state(self, user_id: int) -> None:
        """
        Очистить состояние пользователя.
        
        Args:
            user_id: ID пользователя
        """
        self._machine.clear_state(user_id)

    def update_context(self, user_id: int, context_updates: dict[str, Any]) -> None:
        """
        Обновить контекст состояния.
        
        Args:
            user_id: ID пользователя
            context_updates: обновления контекста
        """
        self._machine.update_context(user_id, context_updates)

    def cleanup_expired(self) -> int:
        """
        Очистить истекшие состояния.
        
        Returns:
            Количество удаленных состояний
        """
        return self._machine.cleanup_expired()




