"""
Settings Service.

Сервис для управления настройками пользователей.
Не знает о Telegram, работает только с DTO и репозиториями.
"""
from __future__ import annotations

from src.app.services.dto import (
    GetSettingsRequest,
    GetSettingsResponse,
    SettingsDTO,
    UpdateSettingsRequest,
    UpdateSettingsResponse,
)
from src.app.services.validation.settings_validator import SettingsValidator
from src.config import FrequencyProfile, get_logger
from src.storage.database import get_async_session
from src.storage.repositories.user_repo import UserRepository

logger = get_logger(__name__)


class SettingsService:
    """
    Сервис для управления настройками пользователей.
    
    Предоставляет бизнес-логику для:
    - Получения настроек
    - Обновления настроек
    """

    def __init__(self, validator: SettingsValidator | None = None) -> None:
        """
        Инициализировать сервис.
        
        Args:
            validator: валидатор настроек (создается новый если None)
        """
        self._validator = validator or SettingsValidator()

    async def get_settings(self, request: GetSettingsRequest) -> GetSettingsResponse:
        """
        Получить настройки пользователя.
        
        Args:
            request: запрос на получение настроек
            
        Returns:
            Ответ с настройками
        """
        try:
            async with get_async_session() as session:
                user_repo = UserRepository(session)
                user = await user_repo.get_by_tg_id(request.user_id)
                
                if not user or not user.settings:
                    return GetSettingsResponse(
                        success=False,
                        error="User or settings not found",
                    )
                
                settings = user.settings
                settings_dto = SettingsDTO(
                    exchange=settings.exchange,
                    market_type=settings.market_type,
                    selection_mode=settings.selection_mode,
                    timeframes=settings.timeframes,
                    top_n=settings.top_n,
                    confidence_threshold=settings.confidence_threshold,
                    min_rr=settings.min_rr,
                    regime_filter_enabled=settings.regime_filter_enabled,
                    frequency_profile=settings.frequency_profile or FrequencyProfile.MODERATE,
                    auto_subscribe=settings.auto_subscribe,
                )
                
                return GetSettingsResponse(
                    success=True,
                    settings=settings_dto,
                )
        
        except Exception as e:
            logger.error(f"Error getting settings for user {request.user_id}: {e}", exc_info=True)
            return GetSettingsResponse(
                success=False,
                error=str(e),
            )

    async def update_settings(self, request: UpdateSettingsRequest) -> UpdateSettingsResponse:
        """
        Обновить настройки пользователя.
        
        Args:
            request: запрос на обновление настроек
            
        Returns:
            Ответ с обновленными настройками
        """
        try:
            # Валидация запроса
            request = self._validator.validate_update_request(request)
            
            async with get_async_session() as session:
                user_repo = UserRepository(session)
                
                # Обновить настройки
                settings = await user_repo.update_settings(
                    request.user_id,
                    exchange=request.exchange,
                    market_type=request.market_type,
                    selection_mode=request.selection_mode,
                    timeframes=request.timeframes,
                    frequency_profile=request.frequency_profile,
                    confidence_threshold=request.confidence_threshold,
                    min_rr=request.min_rr,
                    regime_filter_enabled=request.regime_filter_enabled,
                    top_n=request.top_n,
                    auto_subscribe=request.auto_subscribe,
                )
                
                if not settings:
                    return UpdateSettingsResponse(
                        success=False,
                        error="User or settings not found",
                    )
                
                # Создать DTO из обновленных настроек
                settings_dto = SettingsDTO(
                    exchange=settings.exchange,
                    market_type=settings.market_type,
                    selection_mode=settings.selection_mode,
                    timeframes=settings.timeframes,
                    top_n=settings.top_n,
                    confidence_threshold=settings.confidence_threshold,
                    min_rr=settings.min_rr,
                    regime_filter_enabled=settings.regime_filter_enabled,
                    frequency_profile=settings.frequency_profile or FrequencyProfile.MODERATE,
                    auto_subscribe=settings.auto_subscribe,
                )
                
                return UpdateSettingsResponse(
                    success=True,
                    settings=settings_dto,
                )
        
        except ValueError as e:
            # Ошибки валидации
            logger.warning(f"Validation error updating settings for user {request.user_id}: {e}")
            return UpdateSettingsResponse(
                success=False,
                error=str(e),
            )
        except Exception as e:
            logger.error(f"Error updating settings for user {request.user_id}: {e}", exc_info=True)
            return UpdateSettingsResponse(
                success=False,
                error=str(e),
            )


