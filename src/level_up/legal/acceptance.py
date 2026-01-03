"""
Acceptance Flow — согласие пользователя при первом запуске.

По ТЗ:
- При первом запуске показывается дисклеймер
- Пользователь должен явно согласиться
- Без согласия функционал недоступен
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, UTC
from typing import TYPE_CHECKING

from src.config import get_logger
from src.level_up.legal.disclaimers import Disclaimers

if TYPE_CHECKING:
    pass

logger = get_logger(__name__)


@dataclass
class AcceptanceStatus:
    """Статус согласия пользователя."""
    
    user_id: int
    accepted: bool
    accepted_at: datetime | None = None
    version: str = "1.0"
    
    def to_dict(self) -> dict:
        """Преобразовать в словарь для сохранения."""
        return {
            "user_id": self.user_id,
            "accepted": self.accepted,
            "accepted_at": self.accepted_at.isoformat() if self.accepted_at else None,
            "version": self.version,
        }


class AcceptanceFlow:
    """
    Управление acceptance flow.
    
    Проверяет и сохраняет согласие пользователя на условия использования.
    
    В production это должно быть связано с БД через ProfileService.
    Здесь — контракт и логика, без привязки к конкретному хранилищу.
    """
    
    CURRENT_VERSION = "1.0"
    
    def __init__(self) -> None:
        """Инициализировать AcceptanceFlow."""
        # В production: инжектим ProfileService или AcceptanceRepository
        pass
    
    @staticmethod
    def get_acceptance_message() -> str:
        """
        Получить текст для acceptance screen.
        
        Returns:
            Текст дисклеймера для показа пользователю
        """
        return (
            Disclaimers.WELCOME_MESSAGE
            + "\n\n"
            + Disclaimers.GENERAL
            + "\n\n"
            "👇 Нажмите кнопку ниже, чтобы продолжить"
        )
    
    @staticmethod
    def get_acceptance_button_text() -> str:
        """Получить текст кнопки согласия."""
        return "✅ Принимаю условия"
    
    @staticmethod
    def get_decline_button_text() -> str:
        """Получить текст кнопки отказа."""
        return "❌ Не принимаю"
    
    @staticmethod
    def get_decline_message() -> str:
        """Получить текст при отказе."""
        return (
            "😔 *Жаль!*\n\n"
            "Без принятия условий использования "
            "мы не можем предоставить доступ к NAUM.\n\n"
            "Если передумаете — просто напишите /start"
        )
    
    async def check_acceptance(self, user_id: int) -> AcceptanceStatus:
        """
        Проверить статус согласия пользователя.
        
        Args:
            user_id: ID пользователя (telegram user_id, не внутренний)
            
        Returns:
            AcceptanceStatus
        """
        from src.app.services.profile import ProfileService
        from src.app.services.profile.profile_service import GetProfileRequest
        
        logger.debug(f"AcceptanceFlow: checking acceptance for user {user_id}")
        
        profile_service = ProfileService()
        profile_response = await profile_service.get_profile(GetProfileRequest(user_id=user_id))
        
        if not profile_response.success or not profile_response.profile:
            # Пользователь не найден или ошибка - считаем что не принял
            return AcceptanceStatus(
                user_id=user_id,
                accepted=False,
            )
        
        profile = profile_response.profile
        accepted = profile.terms_accepted_at is not None
        
        return AcceptanceStatus(
            user_id=user_id,
            accepted=accepted,
            accepted_at=profile.terms_accepted_at,
            version=self.CURRENT_VERSION if accepted else None,
        )
    
    async def record_acceptance(self, user_id: int, accepted: bool = True) -> AcceptanceStatus:
        """
        Записать согласие/отказ пользователя.
        
        Args:
            user_id: ID пользователя (telegram user_id, не внутренний)
            accepted: True = согласился, False = отказался
            
        Returns:
            AcceptanceStatus после записи
        """
        from src.app.services.profile import ProfileService
        from src.app.services.profile.profile_service import UpdateProfileRequest
        
        logger.info(
            f"AcceptanceFlow: user {user_id} "
            f"{'accepted' if accepted else 'declined'} terms"
        )
        
        profile_service = ProfileService()
        update_request = UpdateProfileRequest(
            user_id=user_id,
            terms_accepted_at=datetime.now(UTC) if accepted else None,
        )
        
        update_response = await profile_service.update_profile(update_request)
        
        if not update_response.success:
            logger.error(f"AcceptanceFlow: failed to save acceptance for user {user_id}: {update_response.error}")
            # Возвращаем статус даже если сохранение не удалось
            return AcceptanceStatus(
                user_id=user_id,
                accepted=accepted,
                accepted_at=datetime.now(UTC) if accepted else None,
                version=self.CURRENT_VERSION if accepted else None,
            )
        
        status = AcceptanceStatus(
            user_id=user_id,
            accepted=accepted,
            accepted_at=datetime.now(UTC) if accepted else None,
            version=self.CURRENT_VERSION if accepted else None,
        )
        
        return status
    
    @staticmethod
    def requires_new_acceptance(
        current_status: AcceptanceStatus,
    ) -> bool:
        """
        Проверить, требуется ли новое согласие.
        
        Например, если изменилась версия условий.
        
        Args:
            current_status: текущий статус
            
        Returns:
            True если нужно повторное согласие
        """
        if not current_status.accepted:
            return True
        
        # Проверяем версию
        if current_status.version != AcceptanceFlow.CURRENT_VERSION:
            return True
        
        return False

