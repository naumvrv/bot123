"""
Настройка логирования через loguru.
"""
from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from loguru import logger

from src.common.logging.context import get_request_id

if TYPE_CHECKING:
    from src.config.settings import Settings


def setup_logging(settings: Settings) -> None:
    """
    Настроить логирование для приложения.

    Args:
        settings: объект настроек с уровнем логирования
    """
    # Удаляем дефолтный handler
    logger.remove()

    # Формат для консоли
    console_format = (
        "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
        "<level>{message}</level>"
    )

    # Добавляем консольный вывод
    logger.add(
        sys.stderr,
        format=console_format,
        level=settings.log_level,
        colorize=True,
        backtrace=True,
        diagnose=True,
    )

    # Файловый лог (ротация по размеру, human-readable)
    logger.add(
        "logs/bot_{time:YYYY-MM-DD}.log",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} | {message}",
        level="DEBUG",
        rotation="100 MB",
        retention="30 days",
        compression="gz",
        enqueue=True,  # потокобезопасность
    )

    # Structured JSON лог (для production monitoring)
    logger.add(
        "logs/bot_{time:YYYY-MM-DD}.json",
        format="{message}",
        level=settings.log_level,
        rotation="100 MB",
        retention="30 days",
        compression="gz",
        serialize=True,  # JSON формат
        enqueue=True,
    )

    logger.info(f"Logging configured with level: {settings.log_level}")


def get_logger(name: str) -> logger:
    """
    Получить логгер с заданным именем и request_id.

    Args:
        name: имя модуля/компонента

    Returns:
        настроенный логгер с привязкой к request_id
    """
    # Всегда bind'им request_id из контекста (если отсутствует — "-")
    return logger.bind(name=name, request_id=get_request_id)

