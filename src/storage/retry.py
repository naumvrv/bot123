"""
Утилиты для retry операций с БД.
"""
from __future__ import annotations

import asyncio
from functools import wraps
from typing import Any, Callable, TypeVar

import asyncpg

from src.config import get_logger, get_settings

logger = get_logger(__name__)

T = TypeVar("T")

# Исключения, при которых нужно делать retry
RETRYABLE_EXCEPTIONS = (
    ConnectionError,
    TimeoutError,
    asyncpg.exceptions.ConnectionDoesNotExistError,
    asyncpg.exceptions.InterfaceError,
    asyncpg.exceptions.PostgresConnectionError,
)


def retry_db_operation(
    max_retries: int | None = None,
    retry_delay: float | None = None,
    retry_on: tuple[type[Exception], ...] | None = None,
):
    """
    Декоратор для retry операций с БД.
    
    Args:
        max_retries: максимальное количество попыток (по умолчанию из настроек)
        retry_delay: задержка между попытками в секундах (по умолчанию из настроек)
        retry_on: кортеж исключений для retry (по умолчанию стандартный набор)
    
    Example:
        @retry_db_operation()
        async def some_db_operation():
            ...
    """
    settings = get_settings()
    max_retries = max_retries or settings.db_retry_max_attempts
    retry_delay = retry_delay or settings.db_retry_delay
    retry_on = retry_on or RETRYABLE_EXCEPTIONS

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            last_exception = None
            
            for attempt in range(1, max_retries + 1):
                try:
                    return await func(*args, **kwargs)
                except retry_on as e:
                    last_exception = e
                    if attempt < max_retries:
                        logger.warning(
                            f"DB operation failed (attempt {attempt}/{max_retries}): {e}. "
                            f"Retrying in {retry_delay}s..."
                        )
                        await asyncio.sleep(retry_delay)
                    else:
                        logger.error(
                            f"DB operation failed after {max_retries} attempts: {e}"
                        )
                        raise
                except Exception as e:
                    # Не retry для других исключений
                    logger.error(f"DB operation failed with non-retryable error: {e}")
                    raise
            
            # Должно быть недостижимо, но на всякий случай
            if last_exception:
                raise last_exception
            
            raise RuntimeError("Unexpected retry logic error")

        return wrapper

    return decorator




