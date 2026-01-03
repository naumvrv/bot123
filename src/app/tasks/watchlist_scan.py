"""
Watchlist scan task.

Periodically scans user watchlists and sends notifications for new signals.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from src.config import get_logger
from src.common.logging import bind_request_id

if TYPE_CHECKING:
    from src.app.notifier import SignalBroadcaster

logger = get_logger(__name__)


async def watchlist_scan_task(broadcaster: SignalBroadcaster | None = None) -> None:
    """
    Задача для сканирования watchlist пользователей.
    
    Запускается каждые 5 минут и проверяет все активные watchlist.
    
    Args:
        broadcaster: SignalBroadcaster для отправки уведомлений (если None, получаем из приложения)
    """
    with bind_request_id("task:watchlist_scan"):
        from src.app.services.watchlist_scan import WatchlistScanService
        from src.storage import SignalRepository, get_async_session
        from sqlalchemy import select
        from src.storage.models import User
        
        try:
            service = WatchlistScanService()
            
            # Получаем broadcaster если не передан
            if broadcaster is None:
                try:
                    from src.app.main import _global_app
                    if _global_app and _global_app.broadcaster:
                        broadcaster = _global_app.broadcaster
                    else:
                        logger.warning("No broadcaster available, skipping watchlist scan")
                        return
                except (ImportError, AttributeError):
                    logger.warning("Cannot get broadcaster, skipping watchlist scan")
                    return
            
            # Сканируем все активные watchlist
            results = await service.scan_all_active_watchlists()
            
            total_signals = 0
            users_notified = 0
            
            for user_id, signals in results.items():
                # Получаем Telegram user ID
                async with get_async_session() as session:
                    stmt = select(User).where(User.id == user_id)
                    result = await session.execute(stmt)
                    user = result.scalar_one_or_none()
                    
                    if not user or not user.settings:
                        continue
                    
                    settings = user.settings
                    tg_user_id = user.tg_user_id
                    # Commit выполняется автоматически в get_async_session()
                
                if not signals:
                    continue
                
                users_notified += 1
                
                for signal in signals:
                    # Сохраняем сигнал в БД
                    async with get_async_session() as session:
                        signal_repo = SignalRepository(session)
                        db_signal = await signal_repo.create_or_update_signal(
                            exchange=settings.exchange,
                            market_type=settings.market_type,
                            symbol=signal.symbol,
                            timeframe=signal.timeframe,
                            direction=signal.direction,
                            entry_price=signal.entry_price,
                            entry_zone_low=signal.entry_zone_low,
                            entry_zone_high=signal.entry_zone_high,
                            stop_loss=signal.stop_loss,
                            tp1=signal.tp1,
                            tp2=signal.tp2,
                            tp3=signal.tp3,
                            risk_reward=signal.risk_reward,
                            confidence=signal.confidence,
                            regime_trend=signal.regime.trend,
                            regime_volatility=signal.regime.volatility,
                            reason=signal.reason,
                            features_snapshot=signal.features_snapshot.to_dict() if signal.features_snapshot else None,
                            model_version=signal.model_version,
                        )
                        # Commit выполняется автоматически в get_async_session()
                        signal_id = db_signal.id
                    
                    # Записываем в кэш дедупликатора
                    service.deduplicator.record_sent(
                        user_id=user_id,
                        symbol=signal.symbol,
                        timeframe=signal.timeframe,
                        signal=signal,
                        signal_id=signal_id,
                    )
                    
                    # Отправляем уведомление
                    await broadcaster.notify_watchlist_signal(tg_user_id, signal)
                    total_signals += 1
            
            if total_signals > 0:
                logger.info(f"Watchlist scan: sent {total_signals} signals to {users_notified} users")
            else:
                logger.debug("Watchlist scan: no new signals")
                
        except Exception as e:
            logger.error(f"Watchlist scan task failed: {e}", exc_info=True)

