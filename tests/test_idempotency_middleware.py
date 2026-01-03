"""
Unit-тесты для Idempotency Middleware.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from telegram import Update

from src.delivery.telegram.idempotency import IdempotencyManager
from src.delivery.telegram.middleware.idempotency_middleware import idempotency_middleware


class TestIdempotencyMiddleware:
    """Тесты для Idempotency Middleware."""

    @pytest.fixture
    def mock_update(self) -> Update:
        """Создать mock Update."""
        update = MagicMock(spec=Update)
        update.update_id = 123
        update.effective_user = MagicMock()
        update.effective_user.id = 12345
        update.message = MagicMock()
        update.message.text = "/start"
        return update

    @pytest.fixture
    def mock_context(self) -> MagicMock:
        """Создать mock Context."""
        context = MagicMock()
        context.bot = MagicMock()
        return context

    @pytest.fixture
    def mock_handler(self) -> AsyncMock:
        """Создать mock handler."""
        return AsyncMock()

    @pytest.fixture
    def mock_idempotency_manager(self) -> MagicMock:
        """Создать mock idempotency manager."""
        manager = MagicMock(spec=IdempotencyManager)
        manager.is_duplicate = AsyncMock(return_value=False)
        manager.mark_processed = AsyncMock()
        return manager

    @pytest.mark.asyncio
    async def test_idempotency_middleware_new_request(
        self,
        mock_update: Update,
        mock_context: MagicMock,
        mock_handler: AsyncMock,
        mock_idempotency_manager: MagicMock,
    ) -> None:
        """Тест обработки нового (недублирующегося) запроса."""
        mock_idempotency_manager.check_request.return_value = False
        mock_handler.return_value = None

        with patch(
            "src.delivery.telegram.middleware.idempotency_middleware.get_idempotency_manager"
        ) as mock_get_manager:
            mock_get_manager.return_value = mock_idempotency_manager

            await idempotency_middleware(mock_handler, mock_update, mock_context)

            mock_handler.assert_called_once_with(mock_update, mock_context)
            mock_idempotency_manager.check_request.assert_called_once()
            mock_idempotency_manager.mark_processed.assert_called_once()

    @pytest.mark.asyncio
    async def test_idempotency_middleware_duplicate_request(
        self,
        mock_update: Update,
        mock_context: MagicMock,
        mock_handler: AsyncMock,
        mock_idempotency_manager: MagicMock,
    ) -> None:
        """Тест обработки дублирующегося запроса."""
        mock_idempotency_manager.check_request.return_value = True
        # Если get_result возвращает не-None, handler не должен быть вызван
        mock_idempotency_manager.get_result.return_value = {"cached": "result"}

        with patch(
            "src.delivery.telegram.middleware.idempotency_middleware.get_idempotency_manager"
        ) as mock_get_manager:
            mock_get_manager.return_value = mock_idempotency_manager

            await idempotency_middleware(mock_handler, mock_update, mock_context)

            # Handler не должен быть вызван для дублирующегося запроса с кэшированным результатом
            mock_handler.assert_not_called()
            mock_idempotency_manager.check_request.assert_called_once()
            mock_idempotency_manager.get_result.assert_called_once()
            # mark_processed не должен быть вызван для дубликата
            mock_idempotency_manager.mark_processed.assert_not_called()

    @pytest.mark.asyncio
    async def test_idempotency_middleware_no_user(
        self,
        mock_update: Update,
        mock_context: MagicMock,
        mock_handler: AsyncMock,
        mock_idempotency_manager: MagicMock,
    ) -> None:
        """Тест обработки запроса без пользователя."""
        mock_update.effective_user = None

        await idempotency_middleware(mock_handler, mock_update, mock_context)

        # Handler должен быть вызван, так как нет пользователя для проверки идемпотентности
        mock_handler.assert_called_once_with(mock_update, mock_context)
        # check_request не должен быть вызван, так как нет пользователя
        mock_idempotency_manager.check_request.assert_not_called()

