"""
Сервис уведомлений пользователей.
"""
from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from telegram import Bot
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
    from src.storage.models import Signal

logger = get_logger(__name__)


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
        self._queue: asyncio.Queue = asyncio.Queue()
        self._running = False

    async def put(
        self,
        user_id: int,
        message: str,
        keyboard: any = None,
    ) -> None:
        """Добавить уведомление в очередь."""
        await self._queue.put({
            "user_id": user_id,
            "message": message,
            "keyboard": keyboard,
        })

    async def get(self) -> dict | None:
        """Получить уведомление из очереди."""
        try:
            return await asyncio.wait_for(self._queue.get(), timeout=1.0)
        except TimeoutError:
            return None


class UserNotifier:
    """Сервис отправки уведомлений пользователям."""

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

            user_id = item["user_id"]
            message = item["message"]
            keyboard = item.get("keyboard")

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
        notifier: UserNotifier,
    ) -> None:
        self.notifier = notifier

    async def broadcast_new_signal(
        self,
        signal: SignalCandidate,
        user_ids: list[int],
    ) -> int:
        """
        Разослать новый сигнал подписчикам.

        Args:
            signal: сигнал
            user_ids: список ID пользователей

        Returns:
            количество отправленных уведомлений
        """
        sent = 0
        for user_id in user_ids:
            await self.notifier.notify_new_signal(user_id, signal)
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
        user_ids: list[int],
    ) -> int:
        """Разослать отмену сигнала."""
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
        user_ids: list[int],
    ) -> int:
        """Разослать обновление сигнала."""
        sent = 0
        for user_id in user_ids:
            await self.notifier.notify_signal_updated(user_id, symbol, timeframe, changes)
            sent += 1

        logger.info(f"Broadcasted UPDATED signal {symbol} {timeframe} to {sent} users")
        return sent

