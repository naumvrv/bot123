"""
Подключение к базе данных.
"""
from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session, sessionmaker

from src.config import get_settings
from src.storage.models import Base


def get_sync_engine():
    """Получить синхронный engine (для Alembic)."""
    settings = get_settings()
    return create_engine(settings.database_url, echo=False)


def get_async_engine():
    """Получить асинхронный engine."""
    settings = get_settings()
    # Заменяем postgresql:// на postgresql+asyncpg://
    async_url = settings.database_url.replace("postgresql://", "postgresql+asyncpg://")
    return create_async_engine(
        async_url,
        echo=False,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        pool_recycle=settings.db_pool_recycle,
        pool_pre_ping=True,  # Проверка соединения перед использованием
    )


# Sync session factory (для Alembic и скриптов)
SyncSessionLocal = sessionmaker(bind=get_sync_engine(), expire_on_commit=False)

# Async session factory
AsyncSessionLocal = async_sessionmaker(
    bind=get_async_engine(),
    class_=AsyncSession,
    expire_on_commit=False,
)


@asynccontextmanager
async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Контекстный менеджер для async сессии с автоматическим управлением транзакциями.
    
    Правила использования:
    - Одна бизнес-операция = один `async with get_async_session()`
    - НЕ вызывать session.commit() / session.rollback() вручную
    - Commit выполняется автоматически при успешном выходе из контекста
    - Rollback выполняется автоматически при исключении
    - Репозитории НЕ должны коммитить/роллбэчить
    - Telegram слой НЕ должен управлять транзакциями (только через сервисы)
    """
    from src.config import get_logger
    from src.config.error_logging import log_db_error
    
    logger = get_logger(__name__)
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception as e:
            await session.rollback()
            log_db_error(e, operation="session_commit")
            raise


def get_sync_session() -> Session:
    """Получить sync сессию (для скриптов)."""
    return SyncSessionLocal()


async def init_db() -> None:
    """Создать все таблицы (для разработки)."""
    engine = get_async_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def drop_db() -> None:
    """Удалить все таблицы (осторожно!)."""
    engine = get_async_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

