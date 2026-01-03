"""
User Service.

Сервис для управления пользователями.
Не знает о Telegram, работает только с DTO и репозиториями.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from src.app.services.dto import (
    GetUserProfileRequest,
    GetUserProfileResponse,
    RegisterUserRequest,
    RegisterUserResponse,
)
from src.config import get_logger
from src.storage.database import get_async_session
from src.storage.repositories.user_profile_repository import UserProfileRepository
from src.storage.repositories.user_repo import UserRepository

if TYPE_CHECKING:
    from src.storage.repositories.user_profile_repository import UserProfileRepository
    from src.storage.repositories.user_repo import UserRepository

logger = get_logger(__name__)


class UserService:
    """
    Сервис для управления пользователями.
    
    Предоставляет бизнес-логику для:
    - Регистрации пользователей
    - Получения профилей пользователей
    """

    async def register_user(self, request: RegisterUserRequest) -> RegisterUserResponse:
        """
        Зарегистрировать пользователя или получить существующего.
        
        Args:
            request: запрос на регистрацию
            
        Returns:
            Ответ с результатом регистрации
        """
        try:
            async with get_async_session() as session:
                user_repo = UserRepository(session)
                user, is_new = await user_repo.get_or_create(
                    tg_user_id=request.tg_user_id,
                    username=request.username,
                    first_name=request.first_name,
                    last_name=request.last_name,
                )
                
                # Commit выполняется автоматически в get_async_session()
                if is_new:
                    logger.info(f"New user registered: {request.tg_user_id} (@{request.username})")
                else:
                    logger.debug(f"Existing user retrieved: {request.tg_user_id}")
                
                return RegisterUserResponse(
                    success=True,
                    user_id=user.id,
                    is_new_user=is_new,
                )
        
        except Exception as e:
            logger.error(f"Error registering user {request.tg_user_id}: {e}", exc_info=True)
            return RegisterUserResponse(
                success=False,
                user_id=0,
                is_new_user=False,
                error=str(e),
            )

    async def get_user_profile(self, request: GetUserProfileRequest) -> GetUserProfileResponse:
        """
        Получить профиль пользователя.
        
        Args:
            request: запрос на получение профиля
            
        Returns:
            Ответ с профилем пользователя
        """
        try:
            async with get_async_session() as session:
                user_repo = UserRepository(session)
                user = await user_repo.get_by_tg_id(request.user_id)
                
                if not user:
                    return GetUserProfileResponse(
                        success=False,
                        user_id=request.user_id,
                        error="User not found",
                    )
                
                # Получить профиль
                profile_repo = UserProfileRepository(session)
                profile, _ = await profile_repo.get_or_create_profile(user.id)
                
                # Commit выполняется автоматически в get_async_session()
                # interface_level - это строка, не enum
                interface_level = profile.interface_level if profile.interface_level else "standard"
                return GetUserProfileResponse(
                    success=True,
                    user_id=user.id,
                    username=user.username,
                    interface_level=interface_level,
                )
        
        except Exception as e:
            logger.error(f"Error getting user profile {request.user_id}: {e}", exc_info=True)
            return GetUserProfileResponse(
                success=False,
                user_id=request.user_id,
                error=str(e),
            )


