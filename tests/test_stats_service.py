"""
Unit-тесты для StatsService.
"""
from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.app.services.dto import GetUserStatsRequest, GetUserStatsResponse
from src.app.services.stats import StatsService
from src.storage.models import Signal, User, UserSubscription, UserWatchlist


class TestStatsService:
    """Тесты для StatsService."""

    @pytest.fixture
    def stats_service(self) -> StatsService:
        """Создать экземпляр StatsService."""
        return StatsService()

    @pytest.fixture
    def mock_user(self) -> User:
        """Создать mock пользователя."""
        user = MagicMock(spec=User)
        user.id = 1
        user.tg_user_id = 12345
        return user

    @pytest.fixture
    def mock_subscription(self) -> UserSubscription:
        """Создать mock подписки."""
        subscription = MagicMock(spec=UserSubscription)
        subscription.symbol = "BTC/USDT"
        subscription.is_enabled = True
        return subscription

    @pytest.fixture
    def mock_watchlist(self) -> UserWatchlist:
        """Создать mock watchlist."""
        watchlist = MagicMock(spec=UserWatchlist)
        watchlist.symbols = ["BTC/USDT", "ETH/USDT"]
        return watchlist

    @pytest.fixture
    def mock_signal(self) -> Signal:
        """Создать mock сигнала."""
        signal = MagicMock(spec=Signal)
        signal.id = 1
        signal.symbol = "BTC/USDT"
        signal.is_active = True
        signal.created_at = datetime.now(UTC).replace(tzinfo=None)
        signal.outcome = None
        return signal

    @pytest.mark.asyncio
    async def test_get_user_stats_success(
        self,
        stats_service: StatsService,
        mock_user: User,
        mock_subscription: UserSubscription,
        mock_watchlist: UserWatchlist,
        mock_signal: Signal,
    ) -> None:
        """Тест успешного получения статистики пользователя."""
        request = GetUserStatsRequest(user_id=12345)

        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()
        mock_session_obj.execute = AsyncMock()

        with patch("src.app.services.stats.stats_service.get_async_session") as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session_obj
            mock_get_session.return_value.__aexit__.return_value = None

            with patch("src.app.services.stats.stats_service.UserRepository") as mock_user_repo_class, \
                 patch("src.app.services.stats.stats_service.WatchlistRepository") as mock_watchlist_repo_class, \
                 patch("src.app.services.stats.stats_service.SignalRepository") as mock_signal_repo_class, \
                 patch("src.app.services.stats.stats_service.UserSignalActionRepository") as mock_action_repo_class:
                
                mock_user_repo = MagicMock()
                mock_watchlist_repo = MagicMock()
                mock_signal_repo = MagicMock()
                mock_action_repo = MagicMock()
                
                mock_user_repo_class.return_value = mock_user_repo
                mock_watchlist_repo_class.return_value = mock_watchlist_repo
                mock_signal_repo_class.return_value = mock_signal_repo
                mock_action_repo_class.return_value = mock_action_repo

                async def mock_get_by_tg_id(*args, **kwargs):
                    return mock_user
                async def mock_get_subscriptions(*args, **kwargs):
                    return [mock_subscription]
                async def mock_get_watchlist(*args, **kwargs):
                    return mock_watchlist
                async def mock_get_all_active_signals(*args, **kwargs):
                    return [mock_signal]
                async def mock_get_user_actions(*args, **kwargs):
                    return []
                
                mock_user_repo.get_by_tg_id = mock_get_by_tg_id
                mock_user_repo.get_subscriptions = mock_get_subscriptions
                mock_watchlist_repo.get_watchlist = mock_get_watchlist
                mock_signal_repo.get_all_active_signals = mock_get_all_active_signals
                mock_action_repo.get_user_actions = mock_get_user_actions

                # Мокаем execute для select(Signal)
                mock_result = MagicMock()
                mock_result.scalar_one_or_none.return_value = None
                mock_session_obj.execute.return_value = mock_result

                response = await stats_service.get_user_stats(request)

                assert response.success is True
                assert response.stats is not None
                assert response.stats.subscriptions_count == 1
                assert response.stats.watchlist_count == 2
                assert response.stats.total_received == 0
                assert response.stats.total_used == 0
