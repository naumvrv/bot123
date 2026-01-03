"""
Rate Limiting Middleware для Telegram handlers.

Проверяет лимиты перед выполнением handler.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable

from telegram import Update
from telegram.ext import ContextTypes

from src.config import get_logger
from src.delivery.telegram.rate_limiting import CommandRateLimiter

logger = get_logger(__name__)

# Типы для handler функций
HandlerFunc = Callable[[Update, ContextTypes.DEFAULT_TYPE], Awaitable[None]]


def make_rate_limiting_middleware(
    rate_limiter: CommandRateLimiter,
) -> Callable[[HandlerFunc, Update, ContextTypes.DEFAULT_TYPE], Awaitable[None]]:
    """
    Фабрика для rate limiting middleware с явной зависимостью.
    
    Args:
        rate_limiter: экземпляр CommandRateLimiter
        
    Returns:
        Middleware функция, замкнутая на rate_limiter
    """
    async def rate_limiting_middleware(
        handler: HandlerFunc,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        """
        Middleware для rate limiting команд.
        
        Проверяет лимиты перед выполнением handler и возвращает
        понятное сообщение при превышении.
        """
        if not update.effective_user:
            await handler(update, context)
            return
        
        user_id = update.effective_user.id
        
        # Определить команду
        command = _extract_command(update)
        
        if not rate_limiter.check_limit(user_id, command):
            remaining = rate_limiter.get_remaining(user_id, command)
            message = (
                f"⏳ Слишком много запросов.\n\n"
                f"Осталось: {remaining} команд.\n"
                f"Попробуйте через минуту."
            )
            
            try:
                if update.message:
                    await update.message.reply_text(message)
                elif update.callback_query:
                    await update.callback_query.answer(message, show_alert=True)
            except Exception as e:
                logger.error(f"Failed to send rate limit message: {e}")
            
            return
        
        # Записать выполнение команды
        try:
            await handler(update, context)
            rate_limiter.record_command(user_id, command)
        except Exception:
            # Не записываем команду при ошибке
            raise

    return rate_limiting_middleware


def _extract_command(update: Update) -> str:
    """
    Извлечь имя команды из update.
    
    Args:
        update: Telegram update
        
    Returns:
        Имя команды
    """
    if update.message and update.message.text:
        text = update.message.text.strip()
        if text.startswith("/"):
            # Команда вида /command
            command = text.split()[0][1:].lower()
            return command
    
    if update.callback_query and update.callback_query.data:
        # Callback query - извлечь префикс
        data = update.callback_query.data
        if ":" in data:
            return data.split(":")[0].lower()
        return data.lower()
    
    return "unknown"
