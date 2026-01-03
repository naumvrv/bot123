"""
Unit-тесты для Rate Limiting Middleware.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from telegram import Update

from src.delivery.telegram.middleware.rate_limiting_middleware import rate_limiting_middleware
from src.delivery.telegram.rate_limiting import CommandRateLimiter


class TestRateLimitingMiddleware:
    """Тесты для Rate Limiting Middleware."""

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
    def mock_rate_limiter(self) -> MagicMock:
        """Создать mock rate limiter."""
        limiter = MagicMock(spec=CommandRateLimiter)
        limiter.check_rate_limit = AsyncMock(return_value=(True, None))
        return limiter

    @pytest.mark.asyncio
    async def test_rate_limiting_middleware_allowed(
        self,
        mock_update: Update,
        mock_context: MagicMock,
        mock_handler: AsyncMock,
    ) -> None:
        """Тест успешного прохождения rate limit."""
        mock_handler.return_value = None

        with patch("src.delivery.telegram.middleware.rate_limiting_middleware.get_rate_limiter") as mock_get_limiter:
            mock_rate_limiter = MagicMock()
            mock_rate_limiter.check_limit.return_value = True
            mock_rate_limiter.get_remaining.return_value = 5
            mock_get_limiter.return_value = mock_rate_limiter

            await rate_limiting_middleware(mock_handler, mock_update, mock_context)

            mock_handler.assert_called_once_with(mock_update, mock_context)
            mock_rate_limiter.check_limit.assert_called_once()

    @pytest.mark.asyncio
    async def test_rate_limiting_middleware_rate_limited(
        self,
        mock_update: Update,
        mock_context: MagicMock,
        mock_handler: AsyncMock,
    ) -> None:
        """Тест блокировки из-за rate limit."""
        with patch("src.delivery.telegram.middleware.rate_limiting_middleware.get_rate_limiter") as mock_get_limiter:
            mock_rate_limiter = MagicMock()
            mock_rate_limiter.check_limit.return_value = False  # Заблокировано
            mock_rate_limiter.get_remaining.return_value = 0
            mock_get_limiter.return_value = mock_rate_limiter

            await rate_limiting_middleware(mock_handler, mock_update, mock_context)

            # Handler не должен быть вызван
            mock_handler.assert_not_called()

            # Должно быть отправлено сообщение о rate limit
            mock_update.message.reply_text.assert_called_once()

    @pytest.mark.asyncio
    async def test_rate_limiting_middleware_no_user(
        self,
        mock_update: Update,
        mock_context: MagicMock,
        mock_handler: AsyncMock,
    ) -> None:
        """Тест обработки запроса без пользователя."""
        mock_update.effective_user = None

        await rate_limiting_middleware(mock_handler, mock_update, mock_context)

        # Handler должен быть вызван, так как нет пользователя для проверки rate limit
        mock_handler.assert_called_once_with(mock_update, mock_context)

