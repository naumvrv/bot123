"""
Wrapper для применения middleware к Telegram handlers.

Применяет middleware в правильном порядке:
1. Idempotency
2. Rate Limiting
3. Exception
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

from telegram import Update
from telegram.ext import ContextTypes

from src.delivery.telegram.middleware.exception_middleware import exception_middleware
from src.delivery.telegram.middleware.idempotency_middleware import make_idempotency_middleware
from src.delivery.telegram.middleware.rate_limiting_middleware import make_rate_limiting_middleware

if TYPE_CHECKING:
    from src.delivery.telegram.deps import TelegramDeps

# Типы для handler функций
HandlerFunc = Callable[[Update, ContextTypes.DEFAULT_TYPE], Awaitable[None]]


def make_middleware_applier(
    deps: "TelegramDeps",
) -> Callable[[HandlerFunc], HandlerFunc]:
    """
    Создать функцию для применения middleware с явными зависимостями.
    
    Args:
        deps: контейнер зависимостей Telegram
        
    Returns:
        Функция apply_middleware, замкнутая на deps
    """
    # Создаём middleware, замкнутые на deps
    rate_limiting_mw = make_rate_limiting_middleware(deps.rate_limiter)
    idempotency_mw = make_idempotency_middleware(deps.idempotency_manager)
    
    def apply_middleware(handler: HandlerFunc) -> HandlerFunc:
        """
        Применить все middleware к handler.
        
        Порядок применения:
        1. Idempotency - проверка, был ли запрос уже обработан
        2. Rate Limiting - проверка лимитов
        3. Exception - обработка ошибок
        
        Args:
            handler: функция handler
            
        Returns:
            Обернутый handler с примененными middleware
        """
        async def middleware_wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
            """Обертка, которая применяет все middleware в правильном порядке."""
            # Создаем цепочку middleware
            # Порядок: idempotency -> rate_limiting -> exception -> handler
            
            # Внутренняя функция для exception middleware
            async def exception_wrapped(u: Update, c: ContextTypes.DEFAULT_TYPE) -> None:
                await exception_middleware(handler, u, c)
            
            # Внутренняя функция для rate limiting middleware
            async def rate_limited_handler(u: Update, c: ContextTypes.DEFAULT_TYPE) -> None:
                await rate_limiting_mw(exception_wrapped, u, c)
            
            # Применяем idempotency middleware
            await idempotency_mw(rate_limited_handler, update, context)
        
        return middleware_wrapper
    
    return apply_middleware


# Глобальная переменная для хранения applier (устанавливается при создании бота)
_middleware_applier: Callable[[HandlerFunc], HandlerFunc] | None = None


def set_middleware_applier(applier: Callable[[HandlerFunc], HandlerFunc]) -> None:
    """Установить глобальный middleware applier."""
    global _middleware_applier
    _middleware_applier = applier


def apply_middleware(handler: HandlerFunc) -> HandlerFunc:
    """
    Применить все middleware к handler (совместимость).
    
    Использует глобальный applier, установленный через set_middleware_applier.
    Если applier не установлен, возвращает handler без изменений (для тестов).
    """
    if _middleware_applier is not None:
        return _middleware_applier(handler)
    
    # Fallback: возвращаем handler без middleware (для dev/tests)
    return handler
