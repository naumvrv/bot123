"""
Profile Service.

Сервис для управления профилем пользователя (interface_level, analysis_mode, risk_profile).
Не знает о Telegram, работает только с DTO и репозиториями.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from src.config import get_logger
from src.storage.database import get_async_session
from src.storage.repositories.user_profile_repository import UserProfileRepository
from src.storage.repositories.user_repo import UserRepository

logger = get_logger(__name__)


@dataclass
class GetProfileRequest:
    """Запрос на получение профиля."""
    user_id: int  # tg_user_id


@dataclass
class ProfileDTO:
    """DTO для профиля пользователя."""
    user_id: int
    interface_level: str
    risk_profile: str
    analysis_mode: str
    preferred_timeframes: list[str]
    preferred_symbols: list[str]
    terms_accepted_at: datetime | None = None
    onboarding_completed_at: datetime | None = None
    subscription_level: str = "free"


@dataclass
class GetProfileResponse:
    """Ответ с профилем."""
    success: bool
    profile: ProfileDTO | None = None
    error: str | None = None


@dataclass
class UpdateProfileRequest:
    """Запрос на обновление профиля."""
    user_id: int  # tg_user_id
    interface_level: str | None = None
    risk_profile: str | None = None
    analysis_mode: str | None = None
    preferred_timeframes: list[str] | None = None
    preferred_symbols: list[str] | None = None
    terms_accepted_at: datetime | None = None
    onboarding_completed_at: datetime | None = None
    subscription_level: str | None = None


@dataclass
class UpdateProfileResponse:
    """Ответ на обновление профиля."""
    success: bool
    profile: ProfileDTO | None = None
    error: str | None = None


class ProfileService:
    """
    Сервис для управления профилем пользователя.
    
    Предоставляет бизнес-логику для:
    - Получения профиля
    - Обновления профиля (interface_level, analysis_mode и т.д.)
    """

    async def get_profile(self, request: GetProfileRequest) -> GetProfileResponse:
        """
        Получить профиль пользователя.
        
        Args:
            request: запрос на получение профиля
            
        Returns:
            Ответ с профилем
        """
        try:
            async with get_async_session() as session:
                user_repo = UserRepository(session)
                user = await user_repo.get_by_tg_id(request.user_id)
                
                if not user:
                    return GetProfileResponse(
                        success=False,
                        error="User not found",
                    )
                
                profile_repo = UserProfileRepository(session)
                profile, _ = await profile_repo.get_or_create_profile(user.id)
                
                profile_dto = ProfileDTO(
                    user_id=user.id,
                    interface_level=profile.interface_level,
                    risk_profile=profile.risk_profile,
                    analysis_mode=profile.analysis_mode,
                    preferred_timeframes=profile.preferred_timeframes or [],
                    preferred_symbols=profile.preferred_symbols or [],
                    terms_accepted_at=profile.terms_accepted_at,
                    onboarding_completed_at=profile.onboarding_completed_at,
                    subscription_level=profile.subscription_level,
                )
                
                return GetProfileResponse(
                    success=True,
                    profile=profile_dto,
                )
        
        except Exception as e:
            logger.error(f"Error getting profile for user {request.user_id}: {e}", exc_info=True)
            return GetProfileResponse(
                success=False,
                error=str(e),
            )

    async def update_profile(self, request: UpdateProfileRequest) -> UpdateProfileResponse:
        """
        Обновить профиль пользователя.
        
        Args:
            request: запрос на обновление профиля
            
        Returns:
            Ответ с обновленным профилем
        """
        try:
            async with get_async_session() as session:
                user_repo = UserRepository(session)
                user = await user_repo.get_by_tg_id(request.user_id)
                
                if not user:
                    return UpdateProfileResponse(
                        success=False,
                        error="User not found",
                    )
                
                profile_repo = UserProfileRepository(session)
                profile, _ = await profile_repo.get_or_create_profile(user.id)
                
                # Обновляем только указанные поля
                if request.interface_level is not None:
                    profile.interface_level = request.interface_level
                if request.risk_profile is not None:
                    profile.risk_profile = request.risk_profile
                if request.analysis_mode is not None:
                    profile.analysis_mode = request.analysis_mode
                if request.preferred_timeframes is not None:
                    profile.preferred_timeframes = request.preferred_timeframes
                if request.preferred_symbols is not None:
                    profile.preferred_symbols = request.preferred_symbols
                if request.terms_accepted_at is not None:
                    profile.terms_accepted_at = request.terms_accepted_at
                if request.onboarding_completed_at is not None:
                    profile.onboarding_completed_at = request.onboarding_completed_at
                if request.subscription_level is not None:
                    profile.subscription_level = request.subscription_level
                
                profile_dto = ProfileDTO(
                    user_id=user.id,
                    interface_level=profile.interface_level,
                    risk_profile=profile.risk_profile,
                    analysis_mode=profile.analysis_mode,
                    preferred_timeframes=profile.preferred_timeframes or [],
                    preferred_symbols=profile.preferred_symbols or [],
                    terms_accepted_at=profile.terms_accepted_at,
                    onboarding_completed_at=profile.onboarding_completed_at,
                    subscription_level=profile.subscription_level,
                )
                
                return UpdateProfileResponse(
                    success=True,
                    profile=profile_dto,
                )
        
        except Exception as e:
            logger.error(f"Error updating profile for user {request.user_id}: {e}", exc_info=True)
            return UpdateProfileResponse(
                success=False,
                error=str(e),
            )

    async def get_interface_level(self, tg_user_id: int) -> str:
        """
        Быстрый метод для получения interface_level по Telegram ID.
        
        Args:
            tg_user_id: Telegram user ID
            
        Returns:
            interface_level ("beginner" | "advanced" | "pro")
        """
        response = await self.get_profile(GetProfileRequest(user_id=tg_user_id))
        if response.success and response.profile:
            return response.profile.interface_level
        return "beginner"

    async def get_interface_level_by_internal_id(self, internal_user_id: int) -> str:
        """
        Получить interface_level по внутреннему ID пользователя.
        
        Используется когда уже есть внутренний user.id (не tg_user_id).
        
        Args:
            internal_user_id: Внутренний ID из таблицы users
            
        Returns:
            interface_level ("beginner" | "advanced" | "pro")
        """
        try:
            async with get_async_session() as session:
                profile_repo = UserProfileRepository(session)
                profile = await profile_repo.get_profile(internal_user_id)
                if not profile:
                    return "beginner"
                return profile.interface_level
        except Exception as e:
            logger.error(f"Error getting interface level for internal user {internal_user_id}: {e}")
            return "beginner"

