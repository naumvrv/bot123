"""
Unit-тесты для Exception Middleware.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from telegram import Update
from telegram.error import BadRequest, NetworkError, RetryAfter, TimedOut

from src.delivery.telegram.middleware.exception_middleware import exception_middleware
from src.delivery.telegram.errors import TelegramErrorClassifier


class TestExceptionMiddleware:
    """Тесты для Exception Middleware."""

    @pytest.fixture
    def mock_update(self) -> Update:
        """Создать mock Update."""
        update = MagicMock(spec=Update)
        update.update_id = 123
        update.effective_user = MagicMock()
        update.effective_user.id = 12345
        update.message = AsyncMock()
        update.message.reply_text = AsyncMock()
        update.callback_query = None
        update.effective_message = AsyncMock()
        update.effective_message.reply_text = AsyncMock()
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

    @pytest.mark.asyncio
    async def test_exception_middleware_success(
        self, mock_update: Update, mock_context: MagicMock, mock_handler: AsyncMock
    ) -> None:
        """Тест успешного выполнения handler без ошибок."""
        mock_handler.return_value = None

        await exception_middleware(mock_handler, mock_update, mock_context)

        mock_handler.assert_called_once_with(mock_update, mock_context)

    @pytest.mark.asyncio
    async def test_exception_middleware_retry_after(
        self, mock_update: Update, mock_context: MagicMock, mock_handler: AsyncMock
    ) -> None:
        """Тест обработки RetryAfter ошибки."""
        retry_error = RetryAfter(retry_after=5)
        mock_handler.side_effect = retry_error
        mock_update.message = AsyncMock()
        mock_update.message.reply_text = AsyncMock()

        # Middleware должен обработать ошибку и не пробросить её дальше
        await exception_middleware(mock_handler, mock_update, mock_context)

        # Проверяем, что ошибка была обработана (handler был вызван)
        mock_handler.assert_called_once_with(mock_update, mock_context)

    @pytest.mark.asyncio
    async def test_exception_middleware_network_error(
        self, mock_update: Update, mock_context: MagicMock, mock_handler: AsyncMock
    ) -> None:
        """Тест обработки NetworkError."""
        network_error = NetworkError("Connection failed")
        mock_handler.side_effect = network_error
        mock_update.message = AsyncMock()
        mock_update.message.reply_text = AsyncMock()

        # Middleware должен обработать ошибку и не пробросить её дальше
        await exception_middleware(mock_handler, mock_update, mock_context)

        # Проверяем, что ошибка была обработана (handler был вызван)
        mock_handler.assert_called_once_with(mock_update, mock_context)

    @pytest.mark.asyncio
    async def test_exception_middleware_bad_request(
        self, mock_update: Update, mock_context: MagicMock, mock_handler: AsyncMock
    ) -> None:
        """Тест обработки BadRequest ошибки."""
        bad_request = BadRequest("Bad request")
        mock_handler.side_effect = bad_request
        mock_update.message = AsyncMock()
        mock_update.message.reply_text = AsyncMock()

        # Middleware должен обработать ошибку и не пробросить её дальше
        await exception_middleware(mock_handler, mock_update, mock_context)

        # Проверяем, что ошибка была обработана (handler был вызван)
        mock_handler.assert_called_once_with(mock_update, mock_context)

    @pytest.mark.asyncio
    async def test_exception_middleware_timed_out(
        self, mock_update: Update, mock_context: MagicMock, mock_handler: AsyncMock
    ) -> None:
        """Тест обработки TimedOut ошибки."""
        timeout_error = TimedOut("Request timed out")
        mock_handler.side_effect = timeout_error
        mock_update.message = AsyncMock()
        mock_update.message.reply_text = AsyncMock()

        # Middleware должен обработать ошибку и не пробросить её дальше
        await exception_middleware(mock_handler, mock_update, mock_context)

        # Проверяем, что ошибка была обработана (handler был вызван)
        mock_handler.assert_called_once_with(mock_update, mock_context)

    @pytest.mark.asyncio
    async def test_exception_middleware_unexpected_error(
        self, mock_update: Update, mock_context: MagicMock, mock_handler: AsyncMock
    ) -> None:
        """Тест обработки неожиданной ошибки."""
        unexpected_error = ValueError("Unexpected error")
        mock_handler.side_effect = unexpected_error
        mock_update.message = AsyncMock()
        mock_update.message.reply_text = AsyncMock()

        # Middleware должен обработать ошибку и не пробросить её дальше
        await exception_middleware(mock_handler, mock_update, mock_context)

        # Проверяем, что ошибка была обработана (handler был вызван)
        mock_handler.assert_called_once_with(mock_update, mock_context)

