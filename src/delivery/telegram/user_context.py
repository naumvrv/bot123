"""
User Context Adapter - адаптер для работы с контекстом пользователя.

Этот модуль использует ProfileService для получения данных профиля.
НЕ обращается напрямую к БД - только через сервисный слой.
"""
from __future__ import annotations

from typing import Callable

from src.app.services.profile import ProfileService
from src.app.services.profile.profile_service import GetProfileRequest
from src.delivery.telegram.renderer import SignalRenderer
from src.signals.generator import SignalCandidate

# Level Up imports
from src.config import get_settings
from src.level_up.ux import DecisionFlowRenderer, render_config_from_level
from src.level_up.decision_flow.contracts import DecisionFlowResult


class UserContextAdapter:
    """Адаптер для работы с контекстом пользователя."""

    @staticmethod
    async def get_user_level(user_id: int) -> str:
        """
        Получить уровень интерфейса пользователя.
        
        Args:
            user_id: ID пользователя в таблице users (внутренний ID)
            
        Returns:
            "beginner" | "advanced" | "pro"
        """
        # Для обратной совместимости пытаемся как tg_user_id
        profile_service = ProfileService()
        # Используем быстрый метод
        return await profile_service.get_interface_level(user_id)

    @staticmethod
    async def get_user_level_by_internal_id(internal_user_id: int) -> str:
        """
        Получить уровень интерфейса по внутреннему ID.
        
        Для случаев, когда уже есть внутренний user.id (не tg_user_id).
        
        Args:
            internal_user_id: Внутренний ID из таблицы users
            
        Returns:
            "beginner" | "advanced" | "pro"
        """
        profile_service = ProfileService()
        return await profile_service.get_interface_level_by_internal_id(internal_user_id)

    @staticmethod
    async def should_show_signal(
        user_id: int,
        signal: SignalCandidate,
        mode: str | None = None,
    ) -> bool:
        """
        Проверить, нужно ли показывать сигнал пользователю.
        
        Фильтрует по preferred_timeframes и preferred_symbols из UserProfile.
        
        Args:
            user_id: ID пользователя (tg_user_id)
            signal: кандидат на сигнал
            
        Returns:
            True если нужно показать, False иначе
        """
        profile_service = ProfileService()
        profile_response = await profile_service.get_profile(
            GetProfileRequest(user_id=user_id)
        )
        
        if not profile_response.success or not profile_response.profile:
            # Если профиля нет - показываем все
            return True

        profile = profile_response.profile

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
            user_id: ID пользователя (внутренний user.id)
            
        Returns:
            Функция рендеринга (render_beginner, render_advanced или render_pro)
        """
        level = await UserContextAdapter.get_user_level_by_internal_id(user_id)

        renderers = {
            "beginner": SignalRenderer.render_beginner,
            "advanced": SignalRenderer.render_advanced,
            "pro": SignalRenderer.render_pro,
        }

        return renderers.get(level, SignalRenderer.render_beginner)

    @staticmethod
    async def get_decision_flow_renderer_for_user(user_id: int) -> DecisionFlowRenderer:
        """
        Получить DecisionFlowRenderer для пользователя (Level Up).
        
        Args:
            user_id: ID пользователя (внутренний user.id)
            
        Returns:
            DecisionFlowRenderer с конфигурацией для уровня пользователя
        """
        level = await UserContextAdapter.get_user_level_by_internal_id(user_id)
        config = render_config_from_level(level)
        return DecisionFlowRenderer(config)

    @staticmethod
    async def render_decision_flow_for_user(
        user_id: int,
        result: DecisionFlowResult,
    ) -> str:
        """
        Рендерить DecisionFlowResult для пользователя.
        
        Args:
            user_id: ID пользователя
            result: результат decision-flow
            
        Returns:
            Форматированная строка для Telegram
        """
        renderer = await UserContextAdapter.get_decision_flow_renderer_for_user(user_id)
        return renderer.render(result)

    @staticmethod
    def is_decision_flow_enabled() -> bool:
        """Проверить, включён ли decision-flow для вывода пользователям."""
        settings = get_settings()
        return settings.level_up_decision_flow_enabled

    @staticmethod
    def is_decision_flow_shadow() -> bool:
        """Проверить, включён ли shadow mode (логируем, но не показываем)."""
        settings = get_settings()
        return settings.level_up_decision_flow_shadow
