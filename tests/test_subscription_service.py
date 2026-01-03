"""
Unit-тесты для SubscriptionService.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.app.services.dto import (
    AddSubscriptionRequest,
    AddSubscriptionResponse,
    GetSubscriptionsRequest,
    GetSubscriptionsResponse,
    RemoveSubscriptionRequest,
    RemoveSubscriptionResponse,
)
from src.app.services.subscription import SubscriptionService
from src.storage.models import UserSubscription


class TestSubscriptionService:
    """Тесты для SubscriptionService."""

    @pytest.fixture
    def subscription_service(self) -> SubscriptionService:
        """Создать экземпляр SubscriptionService."""
        return SubscriptionService()

    @pytest.fixture
    def mock_subscription(self) -> UserSubscription:
        """Создать mock подписки."""
        subscription = MagicMock(spec=UserSubscription)
        subscription.id = 1
        subscription.symbol = "BTC/USDT"
        subscription.is_enabled = True
        subscription.timeframes_override = ["1h"]
        return subscription

    @pytest.mark.asyncio
    async def test_get_subscriptions_success(
        self, subscription_service: SubscriptionService, mock_subscription: UserSubscription
    ) -> None:
        """Тест успешного получения подписок."""
        request = GetSubscriptionsRequest(user_id=12345)

        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()

        with patch(
            "src.app.services.subscription.subscription_service.get_async_session"
        ) as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session_obj
            mock_get_session.return_value.__aexit__.return_value = None

            with patch(
                "src.app.services.subscription.subscription_service.UserRepository"
            ) as mock_repo_class:
                mock_repo = MagicMock()
                async def mock_get_subscriptions(*args, **kwargs):
                    return [mock_subscription]
                mock_repo.get_subscriptions = mock_get_subscriptions
                mock_repo_class.return_value = mock_repo

                response = await subscription_service.get_subscriptions(request)

                assert response.success is True
                assert len(response.subscriptions) == 1
                assert response.subscriptions[0].symbol == "BTC/USDT"
                assert response.subscriptions[0].is_active is True

    @pytest.mark.asyncio
    async def test_add_subscription_success(
        self, subscription_service: SubscriptionService, mock_subscription: UserSubscription
    ) -> None:
        """Тест успешного добавления подписки."""
        request = AddSubscriptionRequest(
            user_id=12345,
            symbol="ETH/USDT",
            timeframe="1h",
        )

        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()

        with patch(
            "src.app.services.subscription.subscription_service.get_async_session"
        ) as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session_obj
            mock_get_session.return_value.__aexit__.return_value = None

            with patch(
                "src.app.services.subscription.subscription_service.UserRepository"
            ) as mock_repo_class:
                mock_repo = MagicMock()
                new_subscription = MagicMock(spec=UserSubscription)
                new_subscription.id = 2
                new_subscription.symbol = "ETH/USDT"
                new_subscription.is_enabled = True
                new_subscription.timeframes_override = ["1h"]

                async def mock_add_subscription(*args, **kwargs):
                    return new_subscription
                mock_repo.add_subscription = mock_add_subscription
                mock_repo_class.return_value = mock_repo

                response = await subscription_service.add_subscription(request)

                assert response.success is True
                assert response.subscription is not None
                assert response.subscription.symbol == "ETH/USDT"

    @pytest.mark.asyncio
    async def test_add_subscription_validation_error(self, subscription_service: SubscriptionService) -> None:
        """Тест ошибки валидации при добавлении подписки."""
        request = AddSubscriptionRequest(
            user_id=12345,
            symbol="INVALID_SYMBOL!!!",  # Недопустимый символ
            timeframe="1h",
        )

        response = await subscription_service.add_subscription(request)

        assert response.success is False
        assert response.error is not None

    @pytest.mark.asyncio
    async def test_remove_subscription_success(self, subscription_service: SubscriptionService) -> None:
        """Тест успешного удаления подписки."""
        request = RemoveSubscriptionRequest(
            user_id=12345,
            symbol="BTC/USDT",
            timeframe="1h",
        )

        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()

        with patch(
            "src.app.services.subscription.subscription_service.get_async_session"
        ) as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session_obj
            mock_get_session.return_value.__aexit__.return_value = None

            with patch(
                "src.app.services.subscription.subscription_service.UserRepository"
            ) as mock_repo_class:
                mock_repo = MagicMock()
                async def mock_remove_subscription(*args, **kwargs):
                    return True
                mock_repo.remove_subscription = mock_remove_subscription
                mock_repo_class.return_value = mock_repo

                response = await subscription_service.remove_subscription(request)

                assert response.success is True
