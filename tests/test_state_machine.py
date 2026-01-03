"""
Unit-тесты для State Machine.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.delivery.telegram.state.conversation_states import ConversationState
from src.delivery.telegram.state.state_machine import StateMachine
from src.delivery.telegram.state.state_store import StateStore


class TestStateMachine:
    """Тесты для State Machine."""

    @pytest.fixture
    def mock_state_store(self) -> MagicMock:
        """Создать mock state store."""
        store = MagicMock(spec=StateStore)
        store.get_state = MagicMock(return_value=None)
        store.set_state = MagicMock()
        store.clear_state = MagicMock()
        return store

    @pytest.fixture
    def state_machine(self, mock_state_store: MagicMock) -> StateMachine:
        """Создать экземпляр StateMachine."""
        return StateMachine(store=mock_state_store)

    def test_get_state_default(self, state_machine: StateMachine, mock_state_store: MagicMock) -> None:
        """Тест получения состояния по умолчанию."""
        mock_state_store.get_state.return_value = None

        state = state_machine.get_state(user_id=12345)

        assert state is None
        mock_state_store.get_state.assert_called_once_with(12345)

    def test_get_state_existing(self, state_machine: StateMachine, mock_state_store: MagicMock) -> None:
        """Тест получения существующего состояния."""
        from src.delivery.telegram.state.state_store import UserState

        mock_user_state = MagicMock(spec=UserState)
        mock_user_state.current_state = ConversationState.WAITING_SYMBOL.value
        mock_state_store.get_state.return_value = mock_user_state

        state = state_machine.get_state(user_id=12345)

        assert state is not None
        assert state.current_state == ConversationState.WAITING_SYMBOL.value
        mock_state_store.get_state.assert_called_once_with(12345)

    def test_clear_state(self, state_machine: StateMachine, mock_state_store: MagicMock) -> None:
        """Тест очистки состояния."""
        state_machine.clear_state(user_id=12345)

        mock_state_store.clear_state.assert_called_once_with(12345)

    def test_transition_allowed(self, state_machine: StateMachine, mock_state_store: MagicMock) -> None:
        """Тест разрешенного перехода состояния."""
        from src.delivery.telegram.state.state_store import UserState

        # Настраиваем mock для текущего состояния
        mock_current_state = MagicMock(spec=UserState)
        mock_current_state.current_state = ConversationState.IDLE.value
        mock_current_state.context = {}
        mock_state_store.get_state.return_value = mock_current_state

        # Настраиваем mock для нового состояния
        mock_new_state = MagicMock(spec=UserState)
        mock_new_state.current_state = ConversationState.WAITING_SCAN_PAIR.value
        mock_state_store.get_state.side_effect = [mock_current_state, mock_new_state]

        # Переход из IDLE в WAITING_SCAN_PAIR через событие (согласно STATE_TRANSITIONS)
        result = state_machine.transition(
            user_id=12345,
            event="start_scan_pair",
            data=None,
        )

        assert result is not None
        assert result.current_state == ConversationState.WAITING_SCAN_PAIR.value
        mock_state_store.set_state.assert_called_once()

    def test_transition_invalid(self, state_machine: StateMachine, mock_state_store: MagicMock) -> None:
        """Тест недопустимого перехода состояния."""
        from src.delivery.telegram.state.state_store import UserState

        # Настраиваем mock для текущего состояния
        mock_current_state = MagicMock(spec=UserState)
        mock_current_state.current_state = ConversationState.WAITING_SYMBOL.value
        mock_current_state.context = {}
        mock_state_store.get_state.return_value = mock_current_state

        # Попытка недопустимого перехода
        with pytest.raises(ValueError, match="not allowed"):
            state_machine.transition(
                user_id=12345,
                event="invalid_event",
                data=None,
            )

        # set_state не должен быть вызван для недопустимого перехода
        mock_state_store.set_state.assert_not_called()

