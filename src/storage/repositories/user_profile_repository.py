"""
Репозиторий для работы с UserProfile.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.storage.models import User, UserProfile


class UserProfileRepository:
    """Репозиторий для UserProfile."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_profile(self, user_id: int) -> UserProfile | None:
        """
        Получить профиль пользователя по user_id.
        
        Args:
            user_id: ID пользователя в таблице users
            
        Returns:
            UserProfile или None если не найден
        """
        stmt = (
            select(UserProfile)
            .where(UserProfile.user_id == user_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_profile_by_tg_id(self, tg_user_id: int) -> UserProfile | None:
        """
        Получить профиль пользователя по Telegram ID.
        
        Args:
            tg_user_id: Telegram user ID
            
        Returns:
            UserProfile или None если не найден
        """
        stmt = (
            select(UserProfile)
            .join(User)
            .where(User.tg_user_id == tg_user_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_or_create_profile(
        self,
        user_id: int,
        *,
        interface_level: str = "beginner",
        risk_profile: str = "balanced",
        preferred_timeframes: list[str] | None = None,
        preferred_symbols: list[str] | None = None,
    ) -> tuple[UserProfile, bool]:
        """
        Получить или создать профиль пользователя.
        
        Идемпотентная операция: обрабатывает race conditions через IntegrityError.
        
        Args:
            user_id: ID пользователя в таблице users
            interface_level: уровень интерфейса ("beginner" | "advanced" | "pro")
            risk_profile: профиль риска ("conservative" | "balanced" | "aggressive")
            preferred_timeframes: предпочтительные таймфреймы (пустой список = все)
            preferred_symbols: предпочтительные символы (пустой список = все)
            
        Returns:
            (profile, created): кортеж с профилем и флагом создания
        """
        profile = await self.get_profile(user_id)
        if profile:
            return profile, False

        profile = UserProfile(
            user_id=user_id,
            interface_level=interface_level,
            risk_profile=risk_profile,
            preferred_timeframes=preferred_timeframes or [],
            preferred_symbols=preferred_symbols or [],
        )
        self.session.add(profile)
        try:
            await self.session.flush()
            return profile, True
        except IntegrityError:
            # Race condition: другой процесс создал профиль
            await self.session.rollback()
            profile = await self.get_profile(user_id)
            if profile:
                return profile, False
            raise  # Неизвестная ошибка

    async def update_profile(
        self,
        user_id: int,
        *,
        interface_level: str | None = None,
        risk_profile: str | None = None,
        preferred_timeframes: list[str] | None = None,
        preferred_symbols: list[str] | None = None,
    ) -> UserProfile | None:
        """
        Обновить профиль пользователя.
        
        Args:
            user_id: ID пользователя в таблице users
            interface_level: уровень интерфейса
            risk_profile: профиль риска
            preferred_timeframes: предпочтительные таймфреймы
            preferred_symbols: предпочтительные символы
            
        Returns:
            UserProfile или None если профиль не найден
        """
        profile = await self.get_profile(user_id)
        if not profile:
            return None

        if interface_level is not None:
            profile.interface_level = interface_level
        if risk_profile is not None:
            profile.risk_profile = risk_profile
        if preferred_timeframes is not None:
            profile.preferred_timeframes = preferred_timeframes
        if preferred_symbols is not None:
            profile.preferred_symbols = preferred_symbols

        return profile



