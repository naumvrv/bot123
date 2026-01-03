"""
Exception Middleware для Telegram handlers.

Централизованная обработка исключений с классификацией ошибок.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from telegram import Update
from telegram.ext import ContextTypes

from src.app.services.validation.parameter_validator import ParameterValidator
from src.config import get_logger
from src.delivery.telegram.errors import TelegramErrorClassifier, TelegramErrorType

logger = get_logger(__name__)

# Типы для handler функций
HandlerFunc = Callable[[Update, ContextTypes.DEFAULT_TYPE], Awaitable[None]]


class ValidationError(Exception):
    """Ошибка валидации входных данных."""
    pass


class BusinessLogicError(Exception):
    """Ошибка бизнес-логики."""
    pass


async def exception_middleware(
    handler: HandlerFunc,
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """
    Middleware для централизованной обработки исключений.
    
    Классифицирует ошибки и обрабатывает их соответствующим образом:
    - ValidationError -> понятное сообщение пользователю
    - BusinessLogicError -> логирование + сообщение
    - TelegramError -> классификация + retry
    - Exception -> логирование + graceful degradation
    
    Args:
        handler: функция handler
        update: Telegram update
        context: контекст бота
    """
    error_classifier = TelegramErrorClassifier()
    
    try:
        await handler(update, context)
    
    except ValidationError as e:
        # Валидационные ошибки - понятное сообщение пользователю
        logger.warning(f"Validation error: {e}")
        await _send_error_message(
            update,
            f"❌ Ошибка валидации: {str(e)}",
        )
    
    except BusinessLogicError as e:
        # Бизнес-логика - логирование + сообщение
        logger.error(f"Business logic error: {e}", exc_info=True)
        await _send_error_message(
            update,
            f"⚠️ Ошибка: {str(e)}",
        )
    
    except Exception as e:
        # Классификация ошибок Telegram API
        error_type = error_classifier.classify(e)
        
        if error_type == TelegramErrorType.RATE_LIMIT:
            # Rate limit - специальная обработка
            retry_delay = error_classifier.get_retry_delay(error_type, e)
            logger.warning(f"Rate limit exceeded: retry after {retry_delay}s")
            await _send_error_message(
                update,
                error_classifier.get_user_message(error_type),
            )
        
        elif error_type == TelegramErrorType.FORBIDDEN:
            # Forbidden - логирование + уведомление
            logger.error(f"Forbidden error: {e}")
            await _send_error_message(
                update,
                error_classifier.get_user_message(error_type),
            )
        
        elif error_type in (TelegramErrorType.SERVER_ERROR, TelegramErrorType.NETWORK_ERROR):
            # Server/Network errors - retry с backoff
            logger.error(f"{error_type.value} error: {e}", exc_info=True)
            await _send_error_message(
                update,
                error_classifier.get_user_message(error_type),
            )
        
        else:
            # Неожиданные ошибки - логирование + graceful degradation
            logger.exception(f"Unexpected error in handler: {e}")
            await _send_error_message(
                update,
                error_classifier.get_user_message(error_type),
            )


async def _send_error_message(update: Update, message: str) -> None:
    """
    Отправить сообщение об ошибке пользователю.
    
    Args:
        update: Telegram update
        message: текст сообщения
    """
    try:
        if update.message:
            await update.message.reply_text(message)
        elif update.callback_query:
            await update.callback_query.answer(message, show_alert=True)
        elif update.effective_message:
            await update.effective_message.reply_text(message)
    except Exception as e:
        # Если не удалось отправить сообщение, логируем
        logger.error(f"Failed to send error message: {e}")


