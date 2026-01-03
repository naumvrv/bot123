"""
Stats Service.

Сервис для получения статистики пользователей.
Не знает о Telegram, работает только с DTO и репозиториями.
"""
from __future__ import annotations

from src.app.services.dto import GetUserStatsRequest, GetUserStatsResponse, UserStatsDTO
from src.config import get_logger
from src.storage.database import get_async_session
from src.storage.repositories.signal_repo import SignalRepository
from src.storage.repositories.user_repo import UserRepository
from src.storage import UserSignalActionRepository
from src.storage.repositories.watchlist_repository import WatchlistRepository

logger = get_logger(__name__)


class StatsService:
    """
    Сервис для получения статистики пользователей.
    
    Предоставляет бизнес-логику для:
    - Получения статистики пользователя
    """

    async def get_user_stats(self, request: GetUserStatsRequest) -> GetUserStatsResponse:
        """
        Получить статистику пользователя.
        
        Args:
            request: запрос на получение статистики
            
        Returns:
            Ответ со статистикой
        """
        try:
            async with get_async_session() as session:
                user_repo = UserRepository(session)
                user = await user_repo.get_by_tg_id(request.user_id)
                
                if not user:
                    return GetUserStatsResponse(
                        success=False,
                        error="User not found",
                    )
                
                # Получить подписки
                subscriptions = await user_repo.get_subscriptions(user.id)
                subscriptions_count = len(subscriptions) if subscriptions else 0
                
                # Получить watchlist (используем user.id, так как get_watchlist принимает user_id)
                watchlist_repo = WatchlistRepository(session)
                watchlist = await watchlist_repo.get_watchlist(user.id)
                watchlist_count = len(watchlist.symbols) if watchlist else 0
                
                # Получить сигналы
                signal_repo = SignalRepository(session)
                all_signals = await signal_repo.get_all_active_signals()
                
                # Подсчитать сигналы пользователя (по подпискам)
                user_signals = []
                user_symbols = {sub.symbol for sub in subscriptions if sub.is_enabled}
                
                for signal in all_signals:
                    if signal.symbol in user_symbols:
                        user_signals.append(signal)
                
                total_signals = len(user_signals)
                active_signals = sum(1 for s in user_signals if s.is_active)
                
                # Получить действия пользователя для статистики
                action_repo = UserSignalActionRepository(session)
                all_actions = await action_repo.get_user_actions(user.id)
                total_received = len(all_actions)
                
                # Получить FOLLOW действия
                follow_actions = await action_repo.get_user_actions(user.id, action="FOLLOW")
                total_used = len(follow_actions)
                
                # Подсчитать TP/SL для FOLLOW сигналов
                tp_count = 0
                sl_count = 0
                
                # Получаем сигналы для FOLLOW действий
                from sqlalchemy import select
                from src.storage.models import Signal
                
                for action in follow_actions:
                    stmt = select(Signal).where(Signal.id == action.signal_id)
                    result = await session.execute(stmt)
                    signal = result.scalar_one_or_none()
                    if signal and signal.outcome:
                        if signal.outcome == "tp":
                            tp_count += 1
                        elif signal.outcome == "sl":
                            sl_count += 1
                
                # Найти последнее сканирование (можно улучшить, добавив поле в БД)
                last_scan_at = None
                if user_signals:
                    last_signal = max(user_signals, key=lambda s: s.created_at)
                    last_scan_at = last_signal.created_at
                
                stats_dto = UserStatsDTO(
                    total_signals=total_signals,
                    active_signals=active_signals,
                    subscriptions_count=subscriptions_count,
                    watchlist_count=watchlist_count,
                    last_scan_at=last_scan_at,
                    total_received=total_received,
                    total_used=total_used,
                    tp_count=tp_count,
                    sl_count=sl_count,
                )
                
                return GetUserStatsResponse(
                    success=True,
                    stats=stats_dto,
                )
        
        except Exception as e:
            logger.error(f"Error getting stats for user {request.user_id}: {e}", exc_info=True)
            return GetUserStatsResponse(
                success=False,
                error=str(e),
            )

