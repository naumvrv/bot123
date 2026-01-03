"""
Сервис уведомлений пользователей.
"""
from __future__ import annotations

import asyncio
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from telegram import Bot, InlineKeyboardMarkup, ReplyKeyboardMarkup
from telegram.constants import ParseMode
from telegram.error import TelegramError

from src.config import get_logger, get_settings
from src.delivery.telegram.formatters import (
    format_signal_cancelled,
    format_signal_updated,
)
from src.delivery.telegram.keyboards import get_signal_keyboard
from src.delivery.telegram.user_context import UserContextAdapter
from src.signals.generator import SignalCandidate

if TYPE_CHECKING:
    from src.app.notifications.service import NotificationService
    from src.storage.models import Signal

logger = get_logger(__name__)


@dataclass
class NotificationItem:
    """Элемент очереди уведомлений."""
    
    user_id: int
    message: str
    keyboard: InlineKeyboardMarkup | ReplyKeyboardMarkup | None = None


class RateLimiter:
    """Rate limiter для уведомлений."""

    def __init__(self, max_per_minute: int) -> None:
        self.max_per_minute = max_per_minute
        self._user_timestamps: dict[int, list[datetime]] = defaultdict(list)

    def can_send(self, user_id: int) -> bool:
        """Проверить, можно ли отправить уведомление."""
        now = datetime.now(UTC).replace(tzinfo=None)
        cutoff = now - timedelta(minutes=1)

        # Очищаем старые записи
        self._user_timestamps[user_id] = [
            ts for ts in self._user_timestamps[user_id] if ts > cutoff
        ]

        return len(self._user_timestamps[user_id]) < self.max_per_minute

    def record_send(self, user_id: int) -> None:
        """Записать отправку."""
        self._user_timestamps[user_id].append(datetime.now(UTC).replace(tzinfo=None))


class NotificationQueue:
    """Очередь уведомлений с обработкой backoff."""

    def __init__(self) -> None:
        self._queue: asyncio.Queue[NotificationItem] = asyncio.Queue()
        self._running = False

    async def put(
        self,
        user_id: int,
        message: str,
        keyboard: InlineKeyboardMarkup | ReplyKeyboardMarkup | None = None,
    ) -> None:
        """Добавить уведомление в очередь."""
        item = NotificationItem(
            user_id=user_id,
            message=message,
            keyboard=keyboard,
        )
        await self._queue.put(item)

    async def get(self) -> NotificationItem | None:
        """Получить уведомление из очереди."""
        try:
            return await asyncio.wait_for(self._queue.get(), timeout=1.0)
        except TimeoutError:
            return None


class UserNotifier:
    """
    Сервис отправки уведомлений пользователям.
    
    Управляет очередью уведомлений, rate limiting и асинхронной отправкой
    сообщений через Telegram Bot API. Гарантирует контролируемую нагрузку
    на API и предотвращает спам.
    """

    def __init__(self, bot: Bot) -> None:
        self.bot = bot
        self.settings = get_settings()
        self.rate_limiter = RateLimiter(self.settings.max_notifications_per_minute)
        self._queue = NotificationQueue()
        self._running = False
        self._worker_task: asyncio.Task | None = None

    async def start(self) -> None:
        """Запустить обработчик очереди."""
        self._running = True
        self._worker_task = asyncio.create_task(self._process_queue())
        logger.info("Notifier started")

    async def stop(self) -> None:
        """Остановить обработчик."""
        self._running = False
        if self._worker_task:
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass
        logger.info("Notifier stopped")

    async def _process_queue(self) -> None:
        """Обработка очереди уведомлений."""
        while self._running:
            item = await self._queue.get()
            if item is None:
                continue

            user_id = item.user_id
            message = item.message
            keyboard = item.keyboard

            if not self.rate_limiter.can_send(user_id):
                logger.warning(f"Rate limit exceeded for user {user_id}")
                continue

            try:
                await self.bot.send_message(
                    chat_id=user_id,
                    text=message,
                    parse_mode=ParseMode.MARKDOWN,
                    reply_markup=keyboard,
                )
                self.rate_limiter.record_send(user_id)
                logger.debug(f"Notification sent to {user_id}")

            except TelegramError as e:
                logger.error(f"Failed to send notification to {user_id}: {e}")
                # Retry logic с backoff
                await asyncio.sleep(1)

    async def notify_new_signal(
        self,
        user_id: int,
        signal: SignalCandidate,
        signal_id: int = 0,
    ) -> None:
        """
        Уведомить о новом сигнале.
        
        Args:
            user_id: ID пользователя
            signal: кандидат на сигнал
            signal_id: ID сигнала в БД (0 если еще не сохранен)
        """
        # Проверяем, нужно ли показывать сигнал пользователю
        should_show = await UserContextAdapter.should_show_signal(user_id, signal)
        if not should_show:
            logger.debug(f"Skipping signal {signal.symbol} {signal.timeframe} for user {user_id} (filtered by preferences)")
            return

        # Получаем рендерер для пользователя
        renderer = await UserContextAdapter.get_renderer_for_user(user_id)

        # Рендерим сигнал
        message = renderer(
            signal=signal,
            context=signal.decision_context,
            explanation=signal.explanation,
            rejection_reasons=signal.rejection_reasons,
        )
        keyboard = get_signal_keyboard(signal_id, signal.symbol, signal.timeframe)

        await self._queue.put(user_id, message, keyboard)

    async def notify_signal_cancelled(
        self,
        user_id: int,
        symbol: str,
        timeframe: str,
        reason: str,
    ) -> None:
        """Уведомить об отмене сигнала."""
        message = format_signal_cancelled(symbol, timeframe, reason)
        await self._queue.put(user_id, message)

    async def notify_signal_updated(
        self,
        user_id: int,
        symbol: str,
        timeframe: str,
        changes: str,
    ) -> None:
        """Уведомить об обновлении сигнала."""
        message = format_signal_updated(symbol, timeframe, changes)
        await self._queue.put(user_id, message)



class SignalBroadcaster:
    """Рассылка сигналов подписчикам."""

    def __init__(
        self,
        notifier: UserNotifier | None = None,
        notification_service: "NotificationService | None" = None,
    ) -> None:
        """
        Инициализировать broadcaster.
        
        Args:
            notifier: старый UserNotifier (deprecated, для обратной совместимости)
            notification_service: новый NotificationService
        """
        self.notifier = notifier
        self.notification_service = notification_service

    async def broadcast_new_signal(
        self,
        signal: SignalCandidate,
        user_ids: list[int] | None = None,
        signal_id: int = 0,
    ) -> int:
        """
        Разослать новый сигнал подписчикам.

        Args:
            signal: сигнал
            user_ids: список ID пользователей (deprecated, используется для обратной совместимости)
            signal_id: ID сигнала в БД (для keyboard)

        Returns:
            количество отправленных уведомлений
        """
        if self.notification_service:
            # Новая реализация через NotificationService
            from src.delivery.telegram.keyboards import get_signal_keyboard
            from src.storage import get_async_session
            from src.storage.repositories.notification_subscription_repo import (
                NotificationSubscriptionRepository,
            )
            from src.storage.repositories.user_repo import UserRepository
            
            async with get_async_session() as session:
                subscription_repo = NotificationSubscriptionRepository(session)
                # Получаем активные подписки на new_signal
                subscriptions = await subscription_repo.get_active_subscriptions(
                    event_type="new_signal",
                    channel="telegram",
                )
                
                sent = 0
                for subscription in subscriptions:
                    # Проверяем, нужно ли показывать сигнал пользователю
                    should_show = await UserContextAdapter.should_show_signal(
                        subscription.user_id, signal
                    )
                    if not should_show:
                        continue
                    
                    # Преобразуем SignalCandidate в template_vars
                    template_vars = self._signal_to_template_vars(signal, subscription.user_id)
                    
                    # Получаем keyboard
                    user_repo = UserRepository(session)
                    user = await user_repo.get_by_tg_id(subscription.user.tg_user_id)
                    if user:
                        keyboard = get_signal_keyboard(signal_id, signal.symbol, signal.timeframe)
                        
                        # Отправляем через NotificationService
                        await self.notification_service.send_notification(
                            event_type="new_signal",
                            recipient_id=subscription.id,  # Используем subscription_id
                            template_vars=template_vars,
                            channel="telegram",
                            keyboard=keyboard,
                        )
                        sent += 1
                
                logger.info(
                    f"Broadcasted NEW signal {signal.symbol} {signal.timeframe} "
                    f"{signal.direction.value} to {sent} users"
                )
                return sent
        else:
            # Старая реализация для обратной совместимости
            if not user_ids or not self.notifier:
                logger.warning("Using deprecated broadcast_new_signal without user_ids")
                return 0
            
            sent = 0
            for user_id in user_ids:
                await self.notifier.notify_new_signal(user_id, signal, signal_id)
                sent += 1
            
            logger.info(
                f"Broadcasted NEW signal {signal.symbol} {signal.timeframe} "
                f"{signal.direction.value} to {sent} users"
            )
            return sent

    async def broadcast_signal_cancelled(
        self,
        symbol: str,
        timeframe: str,
        reason: str,
        user_ids: list[int] | None = None,
    ) -> int:
        """Разослать отмену сигнала."""
        if self.notification_service:
            # Новая реализация
            from src.storage import get_async_session
            from src.storage.repositories.notification_subscription_repo import (
                NotificationSubscriptionRepository,
            )
            
            async with get_async_session() as session:
                subscription_repo = NotificationSubscriptionRepository(session)
                subscriptions = await subscription_repo.get_active_subscriptions(
                    event_type="signal_cancelled",
                    channel="telegram",
                )
                
                sent = 0
                for subscription in subscriptions:
                    template_vars = {
                        "symbol": symbol,
                        "timeframe": timeframe,
                        "reason": reason,
                    }
                    
                    await self.notification_service.send_notification(
                        event_type="signal_cancelled",
                        recipient_id=subscription.id,
                        template_vars=template_vars,
                        channel="telegram",
                    )
                    sent += 1
                
                logger.info(f"Broadcasted CANCELLED signal {symbol} {timeframe} to {sent} users")
                return sent
        else:
            # Старая реализация
            if not user_ids or not self.notifier:
                return 0
            
            sent = 0
            for user_id in user_ids:
                await self.notifier.notify_signal_cancelled(user_id, symbol, timeframe, reason)
                sent += 1
            
            logger.info(f"Broadcasted CANCELLED signal {symbol} {timeframe} to {sent} users")
            return sent

    async def broadcast_signal_updated(
        self,
        symbol: str,
        timeframe: str,
        changes: str,
        user_ids: list[int] | None = None,
    ) -> int:
        """Разослать обновление сигнала."""
        if self.notification_service:
            # Новая реализация
            from src.storage import get_async_session
            from src.storage.repositories.notification_subscription_repo import (
                NotificationSubscriptionRepository,
            )
            
            async with get_async_session() as session:
                subscription_repo = NotificationSubscriptionRepository(session)
                subscriptions = await subscription_repo.get_active_subscriptions(
                    event_type="signal_updated",
                    channel="telegram",
                )
                
                sent = 0
                for subscription in subscriptions:
                    template_vars = {
                        "symbol": symbol,
                        "timeframe": timeframe,
                        "changes": changes,
                    }
                    
                    await self.notification_service.send_notification(
                        event_type="signal_updated",
                        recipient_id=subscription.id,
                        template_vars=template_vars,
                        channel="telegram",
                    )
                    sent += 1
                
                logger.info(f"Broadcasted UPDATED signal {symbol} {timeframe} to {sent} users")
                return sent
        else:
            # Старая реализация
            if not user_ids or not self.notifier:
                return 0
            
            sent = 0
            for user_id in user_ids:
                await self.notifier.notify_signal_updated(user_id, symbol, timeframe, changes)
                sent += 1
            
            logger.info(f"Broadcasted UPDATED signal {symbol} {timeframe} to {sent} users")
            return sent

    async def notify_watchlist_signal(
        self,
        user_id: int,
        signal: SignalCandidate,
        signal_id: int = 0,
    ) -> None:
        """
        Отправить уведомление о сигнале из watchlist одному пользователю.
        
        Args:
            user_id: ID пользователя (Telegram user ID)
            signal: сигнал из watchlist
            signal_id: ID сигнала в БД
        """
        # Проверяем analysis_mode пользователя
        from src.storage import UserRepository, UserProfileRepository, get_async_session
        async with get_async_session() as session:
            user_repo = UserRepository(session)
            user = await user_repo.get_by_tg_id(user_id)
            if not user:
                return
            
            profile_repo = UserProfileRepository(session)
            profile = await profile_repo.get_profile(user.id)
        
        # Если у пользователя режим "market_scan", не отправляем watchlist сигналы
        if profile and profile.analysis_mode == "market_scan":
            logger.debug(f"Skipping watchlist signal for user {user_id} (analysis_mode=market_scan)")
            return
        
        if self.notification_service:
            # Новая реализация
            from src.delivery.telegram.keyboards import get_signal_keyboard
            from src.storage.repositories.notification_subscription_repo import (
                NotificationSubscriptionRepository,
            )
            
            subscription_repo = NotificationSubscriptionRepository(session)
            subscriptions = await subscription_repo.get_active_subscriptions(
                event_type="new_signal",
                channel="telegram",
                user_id=user.id,
            )
            
            if subscriptions:
                subscription = subscriptions[0]
                template_vars = self._signal_to_template_vars(signal, user.id)
                keyboard = get_signal_keyboard(signal_id, signal.symbol, signal.timeframe)
                
                await self.notification_service.send_notification(
                    event_type="new_signal",
                    recipient_id=subscription.id,
                    template_vars=template_vars,
                    channel="telegram",
                    keyboard=keyboard,
                )
        else:
            # Старая реализация
            if self.notifier:
                await self.notifier.notify_new_signal(user_id, signal, signal_id)

    def _signal_to_template_vars(self, signal: SignalCandidate, user_id: int) -> dict:
        """
        Преобразовать SignalCandidate в template_vars.
        
        Args:
            signal: кандидат на сигнал
            user_id: ID пользователя (для получения уровня интерфейса)
            
        Returns:
            Словарь переменных для шаблона
        """
        from decimal import Decimal
        
        def fmt_price(p: Decimal) -> str:
            return f"{float(p):.8g}"
        
        direction_emoji = {
            "BUY": "🟢",
            "SELL": "🔴",
        }
        
        return {
            "symbol": signal.symbol,
            "timeframe": signal.timeframe,
            "direction": signal.direction.value,
            "direction_emoji": direction_emoji.get(signal.direction.value, "⚪"),
            "confidence": f"{signal.confidence:.0%}",
            "risk_reward": f"{signal.risk_reward:.1f}",
            "entry_price": fmt_price(signal.entry_price),
            "entry_zone_low": fmt_price(signal.entry_zone_low),
            "entry_zone_high": fmt_price(signal.entry_zone_high),
            "stop_loss": fmt_price(signal.stop_loss),
            "tp1": fmt_price(signal.tp1),
            "tp2": fmt_price(signal.tp2),
            "tp3": fmt_price(signal.tp3),
            "reasons": signal.reason,
            "model_version": signal.model_version,
        }

