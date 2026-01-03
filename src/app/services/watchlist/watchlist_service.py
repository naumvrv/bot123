"""
Watchlist Service.

Сервис для управления watchlist пользователей.
Не знает о Telegram, работает только с DTO и репозиториями.
"""
from __future__ import annotations

from src.app.services.dto import (
    AddWatchlistSymbolRequest,
    AddWatchlistSymbolResponse,
    GetWatchlistRequest,
    GetWatchlistResponse,
    RemoveWatchlistSymbolRequest,
    RemoveWatchlistSymbolResponse,
    SetWatchlistActivityRequest,
    SetWatchlistActivityResponse,
    UpdateWatchlistTimeframesRequest,
    UpdateWatchlistTimeframesResponse,
    UserWatchlistDTO,
)
from src.app.services.validation.parameter_validator import ParameterValidator
from src.config import get_logger
from src.storage.database import get_async_session
from src.storage.repositories.watchlist_repository import WatchlistRepository

logger = get_logger(__name__)


class WatchlistService:
    """
    Сервис для управления watchlist пользователей.
    
    Предоставляет бизнес-логику для:
    - Получения watchlist
    - Добавления символов в watchlist
    - Удаления символов из watchlist
    """

    def __init__(self, validator: ParameterValidator | None = None) -> None:
        """
        Инициализировать сервис.
        
        Args:
            validator: валидатор параметров (создается новый если None)
        """
        self._validator = validator or ParameterValidator()

    async def get_watchlist(self, request: GetWatchlistRequest) -> GetWatchlistResponse:
        """
        Получить watchlist пользователя.
        
        Args:
            request: запрос на получение watchlist
            
        Returns:
            Ответ с watchlist
        """
        try:
            async with get_async_session() as session:
                watchlist_repo = WatchlistRepository(session)
                watchlist = await watchlist_repo.get_watchlist(request.user_id)
                
                if not watchlist:
                    return GetWatchlistResponse(
                        success=True,
                        watchlist=None,
                    )
                
                # Преобразуем UserWatchlist в DTO
                from src.app.services.dto import UserWatchlistDTO
                watchlist_dto = UserWatchlistDTO(
                    id=watchlist.id,
                    user_id=watchlist.user_id,
                    symbols=watchlist.symbols,
                    timeframes=watchlist.timeframes,
                    is_active=watchlist.is_active,
                )
                
                return GetWatchlistResponse(
                    success=True,
                    watchlist=watchlist_dto,
                )
        
        except Exception as e:
            logger.error(f"Error getting watchlist for user {request.user_id}: {e}", exc_info=True)
            return GetWatchlistResponse(
                success=False,
                error=str(e),
            )

    async def add_symbol(self, request: AddWatchlistSymbolRequest) -> AddWatchlistSymbolResponse:
        """
        Добавить символ в watchlist.
        
        Args:
            request: запрос на добавление символа
            
        Returns:
            Ответ с результатом добавления
        """
        try:
            # Валидация символа
            symbol = self._validator.validate_symbol(request.symbol)
            
            async with get_async_session() as session:
                watchlist_repo = WatchlistRepository(session)
                result = await watchlist_repo.add_symbol(request.user_id, symbol)
                
                if not result:
                    return AddWatchlistSymbolResponse(
                        success=False,
                        error="User not found or symbol already in watchlist",
                    )
                
                # Commit выполняется автоматически в get_async_session()
                return AddWatchlistSymbolResponse(
                    success=True,
                    symbol=symbol,
                )
        
        except ValueError as e:
            # Ошибки валидации
            logger.warning(f"Validation error adding symbol to watchlist: {e}")
            return AddWatchlistSymbolResponse(
                success=False,
                error=str(e),
            )
        except Exception as e:
            logger.error(f"Error adding symbol to watchlist: {e}", exc_info=True)
            return AddWatchlistSymbolResponse(
                success=False,
                error=str(e),
            )

    async def remove_symbol(self, request: RemoveWatchlistSymbolRequest) -> RemoveWatchlistSymbolResponse:
        """
        Удалить символ из watchlist.
        
        Args:
            request: запрос на удаление символа
            
        Returns:
            Ответ с результатом удаления
        """
        try:
            # Валидация символа
            symbol = self._validator.validate_symbol(request.symbol)
            
            async with get_async_session() as session:
                watchlist_repo = WatchlistRepository(session)
                removed = await watchlist_repo.remove_symbol(request.user_id, symbol)
                
                if not removed:
                    return RemoveWatchlistSymbolResponse(
                        success=False,
                        error="Symbol not found in watchlist",
                    )
                
                # Commit выполняется автоматически в get_async_session()
                return RemoveWatchlistSymbolResponse(success=True)
        
        except ValueError as e:
            # Ошибки валидации
            logger.warning(f"Validation error removing symbol from watchlist: {e}")
            return RemoveWatchlistSymbolResponse(
                success=False,
                error=str(e),
            )
        except Exception as e:
            logger.error(f"Error removing symbol from watchlist: {e}", exc_info=True)
            return RemoveWatchlistSymbolResponse(
                success=False,
                error=str(e),
            )

    async def update_timeframes(self, request: UpdateWatchlistTimeframesRequest) -> UpdateWatchlistTimeframesResponse:
        """
        Обновить таймфреймы в watchlist.
        
        Args:
            request: запрос на обновление таймфреймов
            
        Returns:
            Ответ с результатом обновления
        """
        try:
            # Валидация таймфреймов
            timeframes = self._validator.validate_timeframes(request.timeframes)
            
            async with get_async_session() as session:
                watchlist_repo = WatchlistRepository(session)
                result = await watchlist_repo.update_timeframes(request.user_id, timeframes)
                
                if not result:
                    return UpdateWatchlistTimeframesResponse(
                        success=False,
                        error="User not found",
                    )
                
                # Commit выполняется автоматически в get_async_session()
                return UpdateWatchlistTimeframesResponse(success=True)
        
        except ValueError as e:
            # Ошибки валидации
            logger.warning(f"Validation error updating watchlist timeframes: {e}")
            return UpdateWatchlistTimeframesResponse(
                success=False,
                error=str(e),
            )
        except Exception as e:
            logger.error(f"Error updating watchlist timeframes: {e}", exc_info=True)
            return UpdateWatchlistTimeframesResponse(
                success=False,
                error=str(e),
            )

    async def set_activity(self, request: SetWatchlistActivityRequest) -> SetWatchlistActivityResponse:
        """
        Включить/выключить отслеживание watchlist.
        
        Args:
            request: запрос на изменение активности
            
        Returns:
            Ответ с результатом изменения
        """
        try:
            async with get_async_session() as session:
                watchlist_repo = WatchlistRepository(session)
                result = await watchlist_repo.set_active(request.user_id, request.is_active)
                
                if not result:
                    return SetWatchlistActivityResponse(
                        success=False,
                        error="User not found or watchlist not exists",
                    )
                
                # Commit выполняется автоматически в get_async_session()
                return SetWatchlistActivityResponse(success=True)
        
        except Exception as e:
            logger.error(f"Error setting watchlist activity: {e}", exc_info=True)
            return SetWatchlistActivityResponse(
                success=False,
                error=str(e),
            )

