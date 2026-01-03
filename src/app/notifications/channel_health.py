"""
Мониторинг состояния каналов доставки уведомлений.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from src.config import get_logger

logger = get_logger(__name__)


@dataclass
class ChannelHealthStatus:
    """Статус здоровья канала."""

    channel: str
    is_available: bool
    success_rate: float  # 0.0 - 1.0
    total_attempts: int
    success_count: int
    failure_count: int
    last_error: str | None
    last_error_time: datetime | None
    last_success_time: datetime | None


class ChannelHealthMonitor:
    """
    Мониторинг состояния каналов доставки.
    
    Отслеживает доступность каналов, success rate и ошибки.
    """

    def __init__(self, window_minutes: int = 60) -> None:
        """
        Инициализировать мониторинг.
        
        Args:
            window_minutes: размер окна для расчёта success rate
        """
        self.window_minutes = window_minutes
        # События: (channel, timestamp) -> (success: bool, error: str | None)
        self._events: dict[str, list[tuple[datetime, bool, str | None]]] = defaultdict(list)

    def record_success(self, channel: str) -> None:
        """
        Записать успешную отправку.
        
        Args:
            channel: имя канала
        """
        now = datetime.now(UTC).replace(tzinfo=None)
        self._events[channel].append((now, True, None))
        self._cleanup_old_events(channel)

    def record_failure(self, channel: str, error_message: str) -> None:
        """
        Записать неудачную отправку.
        
        Args:
            channel: имя канала
            error_message: сообщение об ошибке
        """
        now = datetime.now(UTC).replace(tzinfo=None)
        self._events[channel].append((now, False, error_message))
        logger.warning(f"Channel {channel} failure: {error_message}")
        self._cleanup_old_events(channel)

    def get_health(self, channel: str) -> ChannelHealthStatus:
        """
        Получить статус здоровья канала.
        
        Args:
            channel: имя канала
            
        Returns:
            Статус здоровья канала
        """
        events = self._events.get(channel, [])
        now = datetime.now(UTC).replace(tzinfo=None)
        cutoff = now - timedelta(minutes=self.window_minutes)

        # Фильтруем события в окне
        recent_events = [e for e in events if e[0] > cutoff]

        if not recent_events:
            # Нет событий - считаем канал доступным, но без данных
            return ChannelHealthStatus(
                channel=channel,
                is_available=True,
                success_rate=1.0,
                total_attempts=0,
                success_count=0,
                failure_count=0,
                last_error=None,
                last_error_time=None,
                last_success_time=None,
            )

        total = len(recent_events)
        success_count = sum(1 for _, success, _ in recent_events if success)
        failure_count = total - success_count

        success_rate = success_count / total if total > 0 else 0.0

        # Находим последние ошибку и успех
        last_error = None
        last_error_time = None
        last_success_time = None

        for timestamp, success, error in reversed(recent_events):
            if not success and error and last_error is None:
                last_error = error
                last_error_time = timestamp
            if success and last_success_time is None:
                last_success_time = timestamp

        # Канал считается доступным, если success rate > 0.5
        is_available = success_rate >= 0.5

        return ChannelHealthStatus(
            channel=channel,
            is_available=is_available,
            success_rate=success_rate,
            total_attempts=total,
            success_count=success_count,
            failure_count=failure_count,
            last_error=last_error,
            last_error_time=last_error_time,
            last_success_time=last_success_time,
        )

    def get_all_channels_health(self) -> dict[str, ChannelHealthStatus]:
        """
        Получить статус всех отслеживаемых каналов.
        
        Returns:
            Словарь {channel: health_status}
        """
        channels = set(self._events.keys())
        return {channel: self.get_health(channel) for channel in channels}

    def is_any_channel_available(self) -> bool:
        """
        Проверить, доступен ли хотя бы один канал.
        
        Returns:
            True, если хотя бы один канал доступен
        """
        all_health = self.get_all_channels_health()
        return any(status.is_available for status in all_health.values())

    def _cleanup_old_events(self, channel: str) -> None:
        """
        Очистить старые события для канала.
        
        Args:
            channel: имя канала
        """
        now = datetime.now(UTC).replace(tzinfo=None)
        cutoff = now - timedelta(minutes=self.window_minutes * 2)  # Храним в 2 раза больше для надёжности

        events = self._events[channel]
        self._events[channel] = [e for e in events if e[0] > cutoff]

    def cleanup_all(self) -> None:
        """Очистить все старые события для всех каналов."""
        for channel in list(self._events.keys()):
            self._cleanup_old_events(channel)
            if not self._events[channel]:
                del self._events[channel]




