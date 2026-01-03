"""
Классификация ошибок Telegram API.

Обеспечивает правильную обработку различных типов ошибок Telegram API.
"""
from __future__ import annotations

from enum import Enum

from telegram.error import (
    BadRequest,
    Conflict,
    Forbidden,
    NetworkError,
    RetryAfter,
    TelegramError,
    TimedOut,
)

from src.config import get_logger

logger = get_logger(__name__)


class TelegramErrorType(str, Enum):
    """Типы ошибок Telegram API."""

    RATE_LIMIT = "rate_limit"  # 429
    FORBIDDEN = "forbidden"  # 403
    BAD_REQUEST = "bad_request"  # 400
    NOT_FOUND = "not_found"  # 404
    SERVER_ERROR = "server_error"  # 500
    NETWORK_ERROR = "network_error"
    TIMEOUT = "timeout"
    CONFLICT = "conflict"  # 409
    UNKNOWN = "unknown"


class TelegramErrorClassifier:
    """
    Классификатор ошибок Telegram API.
    
    Классифицирует ошибки и определяет стратегии обработки.
    """

    @staticmethod
    def classify(error: Exception) -> TelegramErrorType:
        """
        Классифицировать ошибку Telegram API.
        
        Args:
            error: исключение от Telegram API
            
        Returns:
            Тип ошибки
        """
        if isinstance(error, RetryAfter):
            return TelegramErrorType.RATE_LIMIT
        
        if isinstance(error, Forbidden):
            return TelegramErrorType.FORBIDDEN
        
        if isinstance(error, BadRequest):
            return TelegramErrorType.BAD_REQUEST
        
        # ChatNotFound может не существовать в некоторых версиях telegram
        # Проверяем через BadRequest с сообщением "chat not found"
        if isinstance(error, BadRequest) and "chat not found" in str(error).lower():
            return TelegramErrorType.NOT_FOUND
        
        if isinstance(error, Conflict):
            return TelegramErrorType.CONFLICT
        
        if isinstance(error, TimedOut):
            return TelegramErrorType.TIMEOUT
        
        if isinstance(error, NetworkError):
            return TelegramErrorType.NETWORK_ERROR
        
        if isinstance(error, TelegramError):
            # Общие ошибки Telegram API (может быть 500)
            error_message = str(error).lower()
            if "server error" in error_message or "500" in error_message:
                return TelegramErrorType.SERVER_ERROR
            return TelegramErrorType.UNKNOWN
        
        return TelegramErrorType.UNKNOWN

    @staticmethod
    def should_retry(error_type: TelegramErrorType) -> bool:
        """
        Определить, нужно ли повторять запрос при ошибке.
        
        Args:
            error_type: тип ошибки
            
        Returns:
            True если нужно повторить, False если нет
        """
        retryable_errors = {
            TelegramErrorType.RATE_LIMIT,
            TelegramErrorType.SERVER_ERROR,
            TelegramErrorType.NETWORK_ERROR,
            TelegramErrorType.TIMEOUT,
        }
        return error_type in retryable_errors

    @staticmethod
    def get_retry_delay(error_type: TelegramErrorType, error: Exception | None = None) -> float:
        """
        Получить задержку перед повторной попыткой.
        
        Args:
            error_type: тип ошибки
            error: исходное исключение (для RetryAfter)
            
        Returns:
            Задержка в секундах
        """
        if error_type == TelegramErrorType.RATE_LIMIT:
            if isinstance(error, RetryAfter):
                return float(error.retry_after)
            # Exponential backoff для rate limit
            return 60.0
        
        if error_type == TelegramErrorType.SERVER_ERROR:
            # Exponential backoff для server errors
            return 5.0
        
        if error_type == TelegramErrorType.NETWORK_ERROR:
            # Exponential backoff для network errors
            return 2.0
        
        if error_type == TelegramErrorType.TIMEOUT:
            # Короткая задержка для timeout
            return 1.0
        
        # По умолчанию не повторяем
        return 0.0

    @staticmethod
    def get_user_message(error_type: TelegramErrorType) -> str:
        """
        Получить понятное сообщение для пользователя.
        
        Args:
            error_type: тип ошибки
            
        Returns:
            Сообщение для пользователя
        """
        messages = {
            TelegramErrorType.RATE_LIMIT: "⏳ Слишком много запросов. Попробуйте через минуту.",
            TelegramErrorType.FORBIDDEN: "❌ Нет доступа. Проверьте настройки бота.",
            TelegramErrorType.BAD_REQUEST: "❌ Некорректный запрос. Попробуйте еще раз.",
            TelegramErrorType.NOT_FOUND: "❌ Чат не найден.",
            TelegramErrorType.SERVER_ERROR: "⚠️ Проблемы с сервером Telegram. Попробуйте позже.",
            TelegramErrorType.NETWORK_ERROR: "⚠️ Проблемы с сетью. Попробуйте позже.",
            TelegramErrorType.TIMEOUT: "⏱️ Превышено время ожидания. Попробуйте еще раз.",
            TelegramErrorType.CONFLICT: "⚠️ Конфликт запросов. Попробуйте еще раз.",
            TelegramErrorType.UNKNOWN: "❌ Произошла ошибка. Попробуйте позже.",
        }
        return messages.get(error_type, messages[TelegramErrorType.UNKNOWN])


