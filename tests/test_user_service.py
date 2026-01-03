"""
Unit-тесты для UserService.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.app.services.dto import (
    GetUserProfileRequest,
    GetUserProfileResponse,
    RegisterUserRequest,
    RegisterUserResponse,
)
from src.app.services.user import UserService
from src.storage import UserProfileRepository, UserRepository
from src.storage.models import User, UserProfile


class TestUserService:
    """Тесты для UserService."""

    @pytest.fixture
    def user_service(self) -> UserService:
        """Создать экземпляр UserService."""
        return UserService()

    @pytest.fixture
    def mock_user(self) -> User:
        """Создать mock пользователя."""
        user = MagicMock(spec=User)
        user.id = 1
        user.tg_user_id = 12345
        user.username = "test_user"
        user.first_name = "Test"
        user.last_name = "User"
        return user

    @pytest.fixture
    def mock_user_profile(self) -> UserProfile:
        """Создать mock профиля пользователя."""
        profile = MagicMock(spec=UserProfile)
        profile.interface_level = MagicMock()
        profile.interface_level.value = "beginner"
        return profile

    @pytest.mark.asyncio
    async def test_register_user_new(self, user_service: UserService, mock_user: User) -> None:
        """Тест регистрации нового пользователя."""
        request = RegisterUserRequest(
            tg_user_id=12345,
            username="test_user",
            first_name="Test",
            last_name="User",
        )

        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()

        with patch("src.app.services.user.user_service.get_async_session") as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session_obj
            mock_get_session.return_value.__aexit__.return_value = None

            with patch("src.app.services.user.user_service.UserRepository") as mock_repo_class:
                mock_repo = MagicMock()
                async def mock_get_or_create(*args, **kwargs):
                    return (mock_user, True)
                mock_repo.get_or_create = mock_get_or_create
                mock_repo_class.return_value = mock_repo

                response = await user_service.register_user(request)

                assert response.success is True
                assert response.user_id == 1
                assert response.is_new_user is True

    @pytest.mark.asyncio
    async def test_register_user_existing(self, user_service: UserService, mock_user: User) -> None:
        """Тест регистрации существующего пользователя."""
        request = RegisterUserRequest(
            tg_user_id=12345,
            username="test_user",
        )

        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()

        with patch("src.app.services.user.user_service.get_async_session") as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session_obj
            mock_get_session.return_value.__aexit__.return_value = None

            with patch("src.app.services.user.user_service.UserRepository") as mock_repo_class:
                mock_repo = MagicMock()
                async def mock_get_or_create(*args, **kwargs):
                    return (mock_user, False)
                mock_repo.get_or_create = mock_get_or_create
                mock_repo_class.return_value = mock_repo

                response = await user_service.register_user(request)

                assert response.success is True
                assert response.user_id == 1
                assert response.is_new_user is False

    @pytest.mark.asyncio
    async def test_register_user_error(self, user_service: UserService) -> None:
        """Тест обработки ошибки при регистрации."""
        request = RegisterUserRequest(tg_user_id=12345)

        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()

        with patch("src.app.services.user.user_service.get_async_session") as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session_obj
            mock_get_session.return_value.__aexit__.return_value = None

            with patch("src.app.services.user.user_service.UserRepository") as mock_repo_class:
                mock_repo = MagicMock()
                async def mock_get_or_create(*args, **kwargs):
                    raise Exception("Database error")
                mock_repo.get_or_create = mock_get_or_create
                mock_repo_class.return_value = mock_repo

                response = await user_service.register_user(request)

                assert response.success is False
                assert response.error is not None
                assert "Database error" in response.error

    @pytest.mark.asyncio
    async def test_get_user_profile(
        self, user_service: UserService, mock_user: User, mock_user_profile: UserProfile
    ) -> None:
        """Тест получения профиля пользователя."""
        request = GetUserProfileRequest(user_id=12345)

        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()

        with patch("src.app.services.user.user_service.get_async_session") as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session_obj
            mock_get_session.return_value.__aexit__.return_value = None

            with patch("src.app.services.user.user_service.UserRepository") as mock_user_repo_class, patch(
                "src.app.services.user.user_service.UserProfileRepository"
            ) as mock_profile_repo_class:
                mock_user_repo = MagicMock()
                mock_profile_repo = MagicMock()
                mock_user_repo_class.return_value = mock_user_repo
                mock_profile_repo_class.return_value = mock_profile_repo

                async def mock_get_by_tg_id(*args, **kwargs):
                    return mock_user
                async def mock_get_or_create_profile(*args, **kwargs):
                    return (mock_user_profile, False)
                
                mock_user_repo.get_by_tg_id = mock_get_by_tg_id
                mock_profile_repo.get_or_create_profile = mock_get_or_create_profile

                response = await user_service.get_user_profile(request)

                assert response.success is True
                assert response.user_id == 1

    @pytest.mark.asyncio
    async def test_get_user_profile_not_found(self, user_service: UserService) -> None:
        """Тест получения профиля несуществующего пользователя."""
        request = GetUserProfileRequest(user_id=12345)

        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()

        with patch("src.app.services.user.user_service.get_async_session") as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session_obj
            mock_get_session.return_value.__aexit__.return_value = None

            with patch("src.app.services.user.user_service.UserRepository") as mock_user_repo_class:
                mock_user_repo = MagicMock()
                mock_user_repo_class.return_value = mock_user_repo

                async def mock_get_by_tg_id(*args, **kwargs):
                    return None
                mock_user_repo.get_by_tg_id = mock_get_by_tg_id

                response = await user_service.get_user_profile(request)

                assert response.success is False
                assert "not found" in response.error.lower()
