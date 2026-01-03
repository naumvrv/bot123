"""
Idempotency Middleware для Telegram handlers.

Обеспечивает идемпотентность команд через кэширование результатов.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable

from telegram import Update
from telegram.ext import ContextTypes

from src.config import get_logger
from src.delivery.telegram.idempotency import IdempotencyManager

logger = get_logger(__name__)

# Типы для handler функций
HandlerFunc = Callable[[Update, ContextTypes.DEFAULT_TYPE], Awaitable[None]]


def make_idempotency_middleware(
    idempotency_manager: IdempotencyManager,
) -> Callable[[HandlerFunc, Update, ContextTypes.DEFAULT_TYPE], Awaitable[None]]:
    """
    Фабрика для idempotency middleware с явной зависимостью.
    
    Args:
        idempotency_manager: экземпляр IdempotencyManager
        
    Returns:
        Middleware функция, замкнутая на idempotency_manager
    """
    async def idempotency_middleware(
        handler: HandlerFunc,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        """
        Middleware для обеспечения идемпотентности команд.
        
        Проверяет, был ли запрос уже обработан, и возвращает
        кэшированный результат при повторном запросе.
        """
        if not update.effective_user:
            await handler(update, context)
            return
        
        user_id = update.effective_user.id
        request_id = str(update.update_id) if update.update_id else ""
        
        if not request_id:
            # Если нет update_id, пропускаем идемпотентность
            await handler(update, context)
            return
        
        # Проверить, был ли запрос уже обработан
        if idempotency_manager.check_request(user_id, request_id):
            # Получить кэшированный результат
            cached_result = idempotency_manager.get_result(user_id, request_id)
            
            if cached_result is not None:
                logger.debug(f"Returning cached result for request {request_id} (user {user_id})")
                # Результат уже был отправлен, ничего не делаем
                return
        
        # Выполнить handler и кэшировать результат
        try:
            await handler(update, context)
            # Пометить как обработанный (результат - None, так как сообщение уже отправлено)
            idempotency_manager.mark_processed(user_id, request_id, None)
        except Exception:
            # При ошибке не кэшируем
            raise

    return idempotency_middleware
