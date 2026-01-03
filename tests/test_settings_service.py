"""
Unit-тесты для SettingsService.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.app.services.dto import (
    GetSettingsRequest,
    GetSettingsResponse,
    UpdateSettingsRequest,
    UpdateSettingsResponse,
)
from src.app.services.settings import SettingsService
from src.config import Exchange, FrequencyProfile, MarketType, SelectionMode
from src.storage.models import User, UserSettings


class TestSettingsService:
    """Тесты для SettingsService."""

    @pytest.fixture
    def settings_service(self) -> SettingsService:
        """Создать экземпляр SettingsService."""
        return SettingsService()

    @pytest.fixture
    def mock_user(self) -> User:
        """Создать mock пользователя."""
        user = MagicMock(spec=User)
        user.id = 1
        user.tg_user_id = 12345
        return user

    @pytest.fixture
    def mock_settings(self) -> UserSettings:
        """Создать mock настроек пользователя."""
        settings = MagicMock(spec=UserSettings)
        settings.exchange = Exchange.BINANCE
        settings.market_type = MarketType.SPOT
        settings.selection_mode = SelectionMode.LIQUIDITY
        settings.timeframes = ["1h", "4h", "1d"]
        settings.top_n = 20
        settings.confidence_threshold = 0.7
        settings.min_rr = 2.0
        settings.regime_filter_enabled = True
        settings.frequency_profile = FrequencyProfile.MODERATE
        return settings

    @pytest.mark.asyncio
    async def test_get_settings_success(
        self, settings_service: SettingsService, mock_user: User, mock_settings: UserSettings
    ) -> None:
        """Тест успешного получения настроек."""
        request = GetSettingsRequest(user_id=12345)
        mock_user.settings = mock_settings

        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()

        with patch("src.app.services.settings.settings_service.get_async_session") as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session_obj
            mock_get_session.return_value.__aexit__.return_value = None

            with patch("src.app.services.settings.settings_service.UserRepository") as mock_repo_class:
                mock_repo = MagicMock()
                async def mock_get_by_tg_id(*args, **kwargs):
                    return mock_user
                mock_repo.get_by_tg_id = mock_get_by_tg_id
                mock_repo_class.return_value = mock_repo

                response = await settings_service.get_settings(request)

                assert response.success is True
                assert response.settings is not None
                assert response.settings.exchange == Exchange.BINANCE
                assert response.settings.market_type == MarketType.SPOT
                assert response.settings.timeframes == ["1h", "4h", "1d"]
                assert response.settings.top_n == 20
                assert response.settings.confidence_threshold == 0.7
                assert response.settings.min_rr == 2.0

    @pytest.mark.asyncio
    async def test_get_settings_user_not_found(self, settings_service: SettingsService) -> None:
        """Тест получения настроек несуществующего пользователя."""
        request = GetSettingsRequest(user_id=12345)

        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()

        with patch("src.app.services.settings.settings_service.get_async_session") as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session_obj
            mock_get_session.return_value.__aexit__.return_value = None

            with patch("src.app.services.settings.settings_service.UserRepository") as mock_repo_class:
                mock_repo = MagicMock()
                async def mock_get_by_tg_id(*args, **kwargs):
                    return None
                mock_repo.get_by_tg_id = mock_get_by_tg_id
                mock_repo_class.return_value = mock_repo

                response = await settings_service.get_settings(request)

                assert response.success is False
                assert "not found" in response.error.lower()

    @pytest.mark.asyncio
    async def test_update_settings_success(
        self, settings_service: SettingsService, mock_user: User, mock_settings: UserSettings
    ) -> None:
        """Тест успешного обновления настроек."""
        request = UpdateSettingsRequest(
            user_id=12345,
            exchange=Exchange.BYBIT,
            confidence_threshold=0.8,
            top_n=30,
        )

        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()

        with patch("src.app.services.settings.settings_service.get_async_session") as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session_obj
            mock_get_session.return_value.__aexit__.return_value = None

            with patch("src.app.services.settings.settings_service.UserRepository") as mock_repo_class:
                mock_repo = MagicMock()
                async def mock_get_by_tg_id(*args, **kwargs):
                    return mock_user
                async def mock_update_settings(*args, **kwargs):
                    # Обновленные настройки
                    updated_settings = MagicMock(spec=UserSettings)
                    updated_settings.exchange = Exchange.BYBIT
                    updated_settings.market_type = MarketType.SPOT
                    updated_settings.selection_mode = SelectionMode.LIQUIDITY
                    updated_settings.timeframes = ["1h", "4h", "1d"]
                    updated_settings.top_n = 30
                    updated_settings.confidence_threshold = 0.8
                    updated_settings.min_rr = 2.0
                    updated_settings.regime_filter_enabled = True
                    updated_settings.frequency_profile = FrequencyProfile.MODERATE
                    return updated_settings
                
                mock_repo.get_by_tg_id = mock_get_by_tg_id
                mock_repo.update_settings = mock_update_settings
                mock_repo_class.return_value = mock_repo

                response = await settings_service.update_settings(request)

                assert response.success is True
                assert response.settings is not None
                assert response.settings.exchange == Exchange.BYBIT
                assert response.settings.top_n == 30
                assert response.settings.confidence_threshold == 0.8

    @pytest.mark.asyncio
    async def test_update_settings_validation_error(self, settings_service: SettingsService) -> None:
        """Тест ошибки валидации при обновлении настроек."""
        request = UpdateSettingsRequest(
            user_id=12345,
            confidence_threshold=1.5,  # Недопустимое значение (> 1.0)
        )

        response = await settings_service.update_settings(request)

        assert response.success is False
        assert "confidence" in response.error.lower() or "validation" in response.error.lower()

    @pytest.mark.asyncio
    async def test_update_settings_user_not_found(self, settings_service: SettingsService) -> None:
        """Тест обновления настроек несуществующего пользователя."""
        request = UpdateSettingsRequest(user_id=12345, exchange=Exchange.BINANCE)

        mock_session_obj = AsyncMock()
        mock_session_obj.commit = AsyncMock()

        with patch("src.app.services.settings.settings_service.get_async_session") as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session_obj
            mock_get_session.return_value.__aexit__.return_value = None

            with patch("src.app.services.settings.settings_service.UserRepository") as mock_repo_class:
                mock_repo = MagicMock()
                async def mock_update_settings(*args, **kwargs):
                    return None  # User not found
                mock_repo.update_settings = mock_update_settings
                mock_repo_class.return_value = mock_repo

                response = await settings_service.update_settings(request)

                assert response.success is False
                assert "not found" in response.error.lower()
