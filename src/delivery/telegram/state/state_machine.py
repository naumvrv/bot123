"""
State Machine для управления состояниями пользователей.

Управляет переходами между состояниями и валидацией переходов.
"""
from __future__ import annotations

from typing import Any

from src.config import get_logger
from src.delivery.telegram.state.conversation_states import ConversationState, STATE_TRANSITIONS
from src.delivery.telegram.state.state_store import StateStore, UserState

logger = get_logger(__name__)


class StateMachine:
    """
    State Machine для управления состояниями пользователей.
    
    Управляет переходами между состояниями и валидацией.
    """

    def __init__(self, store: StateStore | None = None) -> None:
        """
        Инициализировать state machine.
        
        Args:
            store: хранилище состояний (создается новое если None)
        """
        self._store = store or StateStore()

    def transition(
        self,
        user_id: int,
        event: str,
        data: dict[str, Any] | None = None,
    ) -> UserState:
        """
        Выполнить переход состояния.
        
        Args:
            user_id: ID пользователя
            event: событие для перехода
            data: дополнительные данные для контекста
            
        Returns:
            Новое состояние пользователя
            
        Raises:
            ValueError: если переход невозможен
        """
        current_state = self._store.get_state(user_id)
        current_state_name = current_state.current_state if current_state else ConversationState.IDLE.value
        
        # Получить возможные переходы для текущего состояния
        transitions = STATE_TRANSITIONS.get(current_state_name, {})
        
        if event not in transitions:
            raise ValueError(
                f"Transition '{event}' not allowed from state '{current_state_name}'. "
                f"Allowed: {list(transitions.keys())}"
            )
        
        # Выполнить переход
        new_state_name = transitions[event]
        
        # Обновить контекст
        context = (current_state.context.copy() if current_state else {})
        if data:
            context.update(data)
        
        # Сохранить новое состояние
        self._store.set_state(
            user_id=user_id,
            state=new_state_name,
            context=context,
        )
        
        new_state = self._store.get_state(user_id)
        if not new_state:
            raise RuntimeError(f"Failed to create new state for user {user_id}")
        
        logger.debug(
            f"State transition for user {user_id}: {current_state_name} --[{event}]--> {new_state_name}"
        )
        
        return new_state

    def get_state(self, user_id: int) -> UserState | None:
        """
        Получить текущее состояние пользователя.
        
        Args:
            user_id: ID пользователя
            
        Returns:
            Состояние пользователя или None
        """
        return self._store.get_state(user_id)

    def clear_state(self, user_id: int) -> None:
        """
        Очистить состояние пользователя.
        
        Args:
            user_id: ID пользователя
        """
        self._store.clear_state(user_id)
        logger.debug(f"State cleared for user {user_id}")

    def update_context(self, user_id: int, context_updates: dict[str, Any]) -> None:
        """
        Обновить контекст состояния.
        
        Args:
            user_id: ID пользователя
            context_updates: обновления контекста
        """
        self._store.update_context(user_id, context_updates)

    def cleanup_expired(self) -> int:
        """
        Очистить истекшие состояния.
        
        Returns:
            Количество удаленных состояний
        """
        return self._store.cleanup_expired()


