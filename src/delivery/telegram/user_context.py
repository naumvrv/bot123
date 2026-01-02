"""
User Context Adapter - адаптер для работы с контекстом пользователя.
"""
from __future__ import annotations

from typing import Callable

from src.delivery.telegram.renderer import SignalRenderer
from src.signals.generator import SignalCandidate
from src.storage import UserProfileRepository, get_async_session


class UserContextAdapter:
    """Адаптер для работы с контекстом пользователя."""

    @staticmethod
    async def get_user_level(user_id: int) -> str:
        """
        Получить уровень интерфейса пользователя.
        
        Args:
            user_id: ID пользователя в таблице users
            
        Returns:
            "beginner" | "advanced" | "pro"
        """
        async with get_async_session() as session:
            profile_repo = UserProfileRepository(session)
            profile = await profile_repo.get_profile(user_id)
            if not profile:
                # По умолчанию beginner
                return "beginner"
            return profile.interface_level

    @staticmethod
    async def should_show_signal(user_id: int, signal: SignalCandidate) -> bool:
        """
        Проверить, нужно ли показывать сигнал пользователю.
        
        Фильтрует по preferred_timeframes и preferred_symbols из UserProfile.
        
        Args:
            user_id: ID пользователя в таблице users
            signal: кандидат на сигнал
            
        Returns:
            True если нужно показать, False иначе
        """
        async with get_async_session() as session:
            profile_repo = UserProfileRepository(session)
            profile = await profile_repo.get_profile(user_id)
            if not profile:
                # Если профиля нет - показываем все
                return True

            # Проверка таймфреймов
            if profile.preferred_timeframes:
                if signal.timeframe not in profile.preferred_timeframes:
                    return False

            # Проверка символов
            if profile.preferred_symbols:
                if signal.symbol not in profile.preferred_symbols:
                    return False

            return True

    @staticmethod
    async def get_renderer_for_user(user_id: int) -> Callable:
        """
        Получить функцию рендеринга для пользователя.
        
        Args:
            user_id: ID пользователя в таблице users
            
        Returns:
            Функция рендеринга (render_beginner, render_advanced или render_pro)
        """
        level = await UserContextAdapter.get_user_level(user_id)

        renderers = {
            "beginner": SignalRenderer.render_beginner,
            "advanced": SignalRenderer.render_advanced,
            "pro": SignalRenderer.render_pro,
        }

        return renderers.get(level, SignalRenderer.render_beginner)

