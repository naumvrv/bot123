"""
Unit-тесты для WatchlistService.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.app.services.dto import (
    AddWatchlistSymbolRequest,
    AddWatchlistSymbolResponse,
    GetWatchlistRequest,
    GetWatchlistResponse,
    RemoveWatchlistSymbolRequest,
    RemoveWatchlistSymbolResponse,
    SetWatchlistActivityRequest,
    SetWatchlistActivityResponse,
    UpdateWatchlistTimeframesRequest,
    UpdateWatchlistTimeframesResponse,
)
from src.app.services.watchlist import WatchlistService
from src.storage.models import UserWatchlist


class TestWatchlistService:
    """Тесты для WatchlistService."""

    @pytest.fixture
    def watchlist_service(self) -> WatchlistService:
        """Создать экземпляр WatchlistService."""
        return WatchlistService()

    @pytest.fixture
    def mock_watchlist(self) -> UserWatchlist:
        """Создать mock watchlist."""
        watchlist = MagicMock(spec=UserWatchlist)
        watchlist.id = 1
        watchlist.user_id = 1
        watchlist.symbols = ["BTC/USDT", "ETH/USDT"]
        watchlist.timeframes = ["1h", "4h"]
        watchlist.is_active = True
        return watchlist

    @pytest.mark.asyncio
    async def test_get_watchlist_success(
        self, watchlist_service: WatchlistService, mock_watchlist: UserWatchlist
    ) -> None:
        """Тест успешного получения watchlist."""
        request = GetWatchlistRequest(user_id=12345)

        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()

        with patch(
            "src.app.services.watchlist.watchlist_service.get_async_session"
        ) as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session_obj
            mock_get_session.return_value.__aexit__.return_value = None

            with patch(
                "src.app.services.watchlist.watchlist_service.WatchlistRepository"
            ) as mock_repo_class:
                mock_repo = MagicMock()
                async def mock_get_watchlist(*args, **kwargs):
                    return mock_watchlist
                mock_repo.get_watchlist = mock_get_watchlist
                mock_repo_class.return_value = mock_repo

                response = await watchlist_service.get_watchlist(request)

                assert response.success is True
                assert response.watchlist is not None
                assert response.watchlist.symbols == ["BTC/USDT", "ETH/USDT"]
                assert response.watchlist.timeframes == ["1h", "4h"]
                assert response.watchlist.is_active is True

    @pytest.mark.asyncio
    async def test_get_watchlist_not_found(self, watchlist_service: WatchlistService) -> None:
        """Тест получения несуществующего watchlist."""
        request = GetWatchlistRequest(user_id=12345)

        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()

        with patch(
            "src.app.services.watchlist.watchlist_service.get_async_session"
        ) as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session_obj
            mock_get_session.return_value.__aexit__.return_value = None

            with patch(
                "src.app.services.watchlist.watchlist_service.WatchlistRepository"
            ) as mock_repo_class:
                mock_repo = MagicMock()
                async def mock_get_watchlist(*args, **kwargs):
                    return None
                mock_repo.get_watchlist = mock_get_watchlist
                mock_repo_class.return_value = mock_repo

                response = await watchlist_service.get_watchlist(request)

                assert response.success is True
                assert response.watchlist is None

    @pytest.mark.asyncio
    async def test_add_symbol_success(self, watchlist_service: WatchlistService) -> None:
        """Тест успешного добавления символа в watchlist."""
        request = AddWatchlistSymbolRequest(
            user_id=12345,
            symbol="ETH/USDT",
        )

        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()

        with patch(
            "src.app.services.watchlist.watchlist_service.get_async_session"
        ) as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session_obj
            mock_get_session.return_value.__aexit__.return_value = None

            with patch(
                "src.app.services.watchlist.watchlist_service.WatchlistRepository"
            ) as mock_repo_class:
                mock_repo = MagicMock()
                async def mock_add_symbol(*args, **kwargs):
                    return True
                mock_repo.add_symbol = mock_add_symbol
                mock_repo_class.return_value = mock_repo

                response = await watchlist_service.add_symbol(request)

                assert response.success is True
                assert response.symbol == "ETH/USDT"

    @pytest.mark.asyncio
    async def test_add_symbol_already_exists(self, watchlist_service: WatchlistService) -> None:
        """Тест добавления уже существующего символа."""
        request = AddWatchlistSymbolRequest(
            user_id=12345,
            symbol="BTC/USDT",
        )

        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()

        with patch(
            "src.app.services.watchlist.watchlist_service.get_async_session"
        ) as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session_obj
            mock_get_session.return_value.__aexit__.return_value = None

            with patch(
                "src.app.services.watchlist.watchlist_service.WatchlistRepository"
            ) as mock_repo_class:
                mock_repo = MagicMock()
                async def mock_add_symbol(*args, **kwargs):
                    return False  # Символ уже существует
                mock_repo.add_symbol = mock_add_symbol
                mock_repo_class.return_value = mock_repo

                response = await watchlist_service.add_symbol(request)

                assert response.success is False
                assert "already" in response.error.lower() or "not found" in response.error.lower()

    @pytest.mark.asyncio
    async def test_remove_symbol_success(self, watchlist_service: WatchlistService) -> None:
        """Тест успешного удаления символа из watchlist."""
        request = RemoveWatchlistSymbolRequest(
            user_id=12345,
            symbol="BTC/USDT",
        )

        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()

        with patch(
            "src.app.services.watchlist.watchlist_service.get_async_session"
        ) as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session_obj
            mock_get_session.return_value.__aexit__.return_value = None

            with patch(
                "src.app.services.watchlist.watchlist_service.WatchlistRepository"
            ) as mock_repo_class:
                mock_repo = MagicMock()
                async def mock_remove_symbol(*args, **kwargs):
                    return True
                mock_repo.remove_symbol = mock_remove_symbol
                mock_repo_class.return_value = mock_repo

                response = await watchlist_service.remove_symbol(request)

                assert response.success is True

    @pytest.mark.asyncio
    async def test_update_timeframes_success(self, watchlist_service: WatchlistService) -> None:
        """Тест успешного обновления таймфреймов."""
        request = UpdateWatchlistTimeframesRequest(
            user_id=12345,
            timeframes=["1h", "4h", "1d"],
        )

        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()

        with patch(
            "src.app.services.watchlist.watchlist_service.get_async_session"
        ) as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session_obj
            mock_get_session.return_value.__aexit__.return_value = None

            with patch(
                "src.app.services.watchlist.watchlist_service.WatchlistRepository"
            ) as mock_repo_class:
                mock_repo = MagicMock()
                async def mock_update_timeframes(*args, **kwargs):
                    return True
                mock_repo.update_timeframes = mock_update_timeframes
                mock_repo_class.return_value = mock_repo

                response = await watchlist_service.update_timeframes(request)

                assert response.success is True

    @pytest.mark.asyncio
    async def test_set_activity_success(self, watchlist_service: WatchlistService) -> None:
        """Тест успешного изменения активности watchlist."""
        request = SetWatchlistActivityRequest(
            user_id=12345,
            is_active=False,
        )

        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()

        with patch(
            "src.app.services.watchlist.watchlist_service.get_async_session"
        ) as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session_obj
            mock_get_session.return_value.__aexit__.return_value = None

            with patch(
                "src.app.services.watchlist.watchlist_service.WatchlistRepository"
            ) as mock_repo_class:
                mock_repo = MagicMock()
                async def mock_set_active(*args, **kwargs):
                    return True
                mock_repo.set_active = mock_set_active
                mock_repo_class.return_value = mock_repo

                response = await watchlist_service.set_activity(request)

                assert response.success is True
