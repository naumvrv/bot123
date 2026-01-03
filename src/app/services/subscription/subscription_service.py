"""
Subscription Service.

Сервис для управления подписками пользователей.
Не знает о Telegram, работает только с DTO и репозиториями.
"""
from __future__ import annotations

from src.app.services.dto import (
    AddSubscriptionRequest,
    AddSubscriptionResponse,
    GetSubscriptionsRequest,
    GetSubscriptionsResponse,
    RemoveSubscriptionRequest,
    RemoveSubscriptionResponse,
    SubscriptionDTO,
)
from src.app.services.validation.parameter_validator import ParameterValidator
from src.config import get_logger
from src.storage.database import get_async_session
from src.storage.repositories.user_repo import UserRepository

logger = get_logger(__name__)


class SubscriptionService:
    """
    Сервис для управления подписками пользователей.
    
    Предоставляет бизнес-логику для:
    - Получения подписок
    - Добавления подписок
    - Удаления подписок
    """

    def __init__(self, validator: ParameterValidator | None = None) -> None:
        """
        Инициализировать сервис.
        
        Args:
            validator: валидатор параметров (создается новый если None)
        """
        self._validator = validator or ParameterValidator()

    async def get_subscriptions(self, request: GetSubscriptionsRequest) -> GetSubscriptionsResponse:
        """
        Получить подписки пользователя.
        
        Args:
            request: запрос на получение подписок
            
        Returns:
            Ответ с подписками
        """
        try:
            async with get_async_session() as session:
                user_repo = UserRepository(session)
                subscriptions = await user_repo.get_subscriptions(request.user_id)
                
                if subscriptions is None:
                    return GetSubscriptionsResponse(
                        success=False,
                        error="User not found",
                    )
                
                subscriptions_dto = [
                    SubscriptionDTO(
                        id=sub.id,
                        symbol=sub.symbol,
                        timeframe=sub.timeframes_override[0] if sub.timeframes_override else "",
                        is_active=sub.is_enabled,  # UserSubscription использует is_enabled
                    )
                    for sub in subscriptions
                ]
                
                return GetSubscriptionsResponse(
                    success=True,
                    subscriptions=subscriptions_dto,
                )
        
        except Exception as e:
            logger.error(f"Error getting subscriptions for user {request.user_id}: {e}", exc_info=True)
            return GetSubscriptionsResponse(
                success=False,
                error=str(e),
            )

    async def add_subscription(self, request: AddSubscriptionRequest) -> AddSubscriptionResponse:
        """
        Добавить подписку.
        
        Args:
            request: запрос на добавление подписки
            
        Returns:
            Ответ с результатом добавления
        """
        try:
            # Валидация параметров
            symbol = self._validator.validate_symbol(request.symbol)
            timeframe = self._validator.validate_timeframe(request.timeframe)
            
            async with get_async_session() as session:
                user_repo = UserRepository(session)
                subscription = await user_repo.add_subscription(
                    request.user_id,
                    symbol=symbol,
                    timeframes_override=[timeframe],  # UserRepository использует timeframes_override
                )
                
                if not subscription:
                    return AddSubscriptionResponse(
                        success=False,
                        error="User not found or subscription already exists",
                    )
                
                # Commit выполняется автоматически в get_async_session()
                # Преобразуем timeframes_override в timeframe для DTO
                # Используем первый таймфрейм из override или пустую строку
                timeframe_str = subscription.timeframes_override[0] if subscription.timeframes_override else ""
                
                subscription_dto = SubscriptionDTO(
                    id=subscription.id,
                    symbol=subscription.symbol,
                    timeframe=timeframe_str,
                    is_active=subscription.is_enabled,  # UserSubscription использует is_enabled
                )
                
                return AddSubscriptionResponse(
                    success=True,
                    subscription=subscription_dto,
                )
        
        except ValueError as e:
            # Ошибки валидации
            logger.warning(f"Validation error adding subscription: {e}")
            return AddSubscriptionResponse(
                success=False,
                error=str(e),
            )
        except Exception as e:
            logger.error(f"Error adding subscription: {e}", exc_info=True)
            return AddSubscriptionResponse(
                success=False,
                error=str(e),
            )

    async def remove_subscription(self, request: RemoveSubscriptionRequest) -> RemoveSubscriptionResponse:
        """
        Удалить подписку.
        
        Args:
            request: запрос на удаление подписки
            
        Returns:
            Ответ с результатом удаления
        """
        try:
            # Валидация параметров
            symbol = self._validator.validate_symbol(request.symbol)
            timeframe = self._validator.validate_timeframe(request.timeframe)
            
            async with get_async_session() as session:
                user_repo = UserRepository(session)
                removed = await user_repo.remove_subscription(
                    request.user_id,
                    symbol=symbol,
                )
                
                if not removed:
                    return RemoveSubscriptionResponse(
                        success=False,
                        error="Subscription not found",
                    )
                
                # Commit выполняется автоматически в get_async_session()
                return RemoveSubscriptionResponse(success=True)
        
        except ValueError as e:
            # Ошибки валидации
            logger.warning(f"Validation error removing subscription: {e}")
            return RemoveSubscriptionResponse(
                success=False,
                error=str(e),
            )
        except Exception as e:
            logger.error(f"Error removing subscription: {e}", exc_info=True)
            return RemoveSubscriptionResponse(
                success=False,
                error=str(e),
            )

