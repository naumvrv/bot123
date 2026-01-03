"""
Улучшенное логирование ошибок с контекстом и метриками.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping

from loguru import logger

# Счетчики ошибок по типам
_error_counts: defaultdict[str, int] = defaultdict(int)


def log_error_with_context(
    error: Exception,
    context: Mapping[str, object] | None = None,
    exc_info: bool = True,
) -> None:
    """
    Логировать ошибку с контекстной информацией.
    
    Args:
        error: исключение
        context: дополнительный контекст (user_id, signal_id, etc.)
        exc_info: включать traceback
    """
    error_type = type(error).__name__
    _error_counts[error_type] += 1
    
    context_str = ""
    if context:
        # Безопасная сериализация: преобразуем в str каждое значение
        context_parts = [f"{k}={str(v)}" for k, v in context.items()]
        context_str = f" | Context: {', '.join(context_parts)}"
    
    logger.error(
        f"Error: {error_type}: {str(error)}{context_str}",
        exc_info=exc_info,
    )


def log_db_error(
    error: Exception,
    operation: str,
    context: Mapping[str, object] | None = None,
) -> None:
    """
    Логировать ошибку БД с контекстом операции.
    
    Args:
        error: исключение
        operation: название операции (например, "get_signals_for_outcome_check")
        context: дополнительный контекст
    """
    db_context: dict[str, object] = {"operation": operation}
    if context:
        db_context.update(context)
    
    log_error_with_context(error, db_context, exc_info=True)


def log_signal_error(
    error: Exception,
    signal_id: int | None = None,
    symbol: str | None = None,
    timeframe: str | None = None,
    additional_context: Mapping[str, object] | None = None,
) -> None:
    """
    Логировать ошибку связанную с сигналом.
    
    Args:
        error: исключение
        signal_id: ID сигнала
        symbol: символ
        timeframe: таймфрейм
        additional_context: дополнительный контекст
    """
    context: dict[str, object] = {}
    if signal_id:
        context["signal_id"] = signal_id
    if symbol:
        context["symbol"] = symbol
    if timeframe:
        context["timeframe"] = timeframe
    if additional_context:
        context.update(additional_context)
    
    log_error_with_context(error, context, exc_info=True)


def get_error_stats() -> dict[str, int]:
    """
    Получить статистику ошибок.
    
    Returns:
        словарь {тип_ошибки: количество}
    """
    return dict(_error_counts)


def reset_error_stats() -> None:
    """Сбросить статистику ошибок."""
    _error_counts.clear()



