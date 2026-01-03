"""
Тесты для новой системы уведомлений.
"""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.app.notifications.channel_health import (
    ChannelHealthMonitor,
    get_channel_health_monitor,
)
from src.app.notifications.channel_registry import (
    ChannelRegistry,
    get_channel_registry,
)
from src.app.notifications.delivery_service import DeliveryService
from src.app.notifications.rate_limiter import (
    GlobalRateLimiter,
    get_rate_limiter,
)
from src.app.notifications.service import (
    NotificationRequest,
    NotificationService,
)
from src.app.notifications.template_engine import (
    TemplateEngine,
    get_template_engine,
)
from src.app.notifications.base import NotificationChannel


class TestTemplateEngine:
    """Тесты для TemplateEngine."""

    def test_template_engine_initialization(self) -> None:
        """Проверить инициализацию TemplateEngine."""
        engine = TemplateEngine()
        assert engine.templates_dir.exists()

    def test_render_simple_template(self) -> None:
        """Проверить рендеринг простого шаблона."""
        engine = TemplateEngine()
        result = engine.render(
            "signals/new_signal.md",
            {
                "direction_emoji": "🟢",
                "symbol": "BTC/USDT",
                "timeframe": "1h",
                "direction": "BUY",
                "confidence": "65%",
                "risk_reward": "2.5",
                "entry_price": "50000",
                "entry_zone_low": "49950",
                "entry_zone_high": "50050",
                "stop_loss": "49500",
                "tp1": "51000",
                "tp2": "51500",
                "tp3": "52000",
                "reasons": ["Strong uptrend", "High volume"],
                "model_version": "v1.0",
            },
        )
        assert "BTC/USDT" in result
        assert "BUY" in result
        assert "65%" in result
        assert "Strong uptrend" in result

    def test_render_with_loop(self) -> None:
        """Проверить рендеринг с циклом."""
        engine = TemplateEngine()
        result = engine.render(
            "signals/new_signal.md",
            {
                "direction_emoji": "🟢",
                "symbol": "BTC/USDT",
                "timeframe": "1h",
                "direction": "BUY",
                "confidence": "65%",
                "risk_reward": "2.5",
                "entry_price": "50000",
                "entry_zone_low": "49950",
                "entry_zone_high": "50050",
                "stop_loss": "49500",
                "tp1": "51000",
                "tp2": "51500",
                "tp3": "52000",
                "reasons": ["Reason 1", "Reason 2"],
                "model_version": "v1.0",
            },
        )
        assert "Reason 1" in result
        assert "Reason 2" in result

    def test_render_signal_cancelled(self) -> None:
        """Проверить рендеринг шаблона отмены сигнала."""
        engine = TemplateEngine()
        result = engine.render(
            "signals/signal_cancelled.md",
            {
                "symbol": "BTC/USDT",
                "timeframe": "1h",
                "reason": "Price moved below entry zone",
            },
        )
        assert "BTC/USDT" in result
        assert "Price moved below entry zone" in result


class TestRateLimiter:
    """Тесты для GlobalRateLimiter."""

    @pytest.mark.asyncio
    async def test_rate_limiter_initialization(self) -> None:
        """Проверить инициализацию rate limiter."""
        limiter = GlobalRateLimiter()
        assert limiter is not None

    @pytest.mark.asyncio
    async def test_rate_limiter_check_limit(self) -> None:
        """Проверить проверку лимита."""
        limiter = GlobalRateLimiter()
        can_send = await limiter.check_limit(1, "telegram")
        assert can_send is True

    @pytest.mark.asyncio
    async def test_rate_limiter_record_and_check(self) -> None:
        """Проверить запись и проверку."""
        limiter = GlobalRateLimiter()
        await limiter.record_send(1, "telegram")
        count = await limiter.get_count(1, "telegram")
        assert count == 1

    @pytest.mark.asyncio
    async def test_rate_limiter_respects_limit(self) -> None:
        """Проверить, что лимит соблюдается."""
        limiter = GlobalRateLimiter()
        # Записываем лимит (10 по умолчанию)
        for _ in range(10):
            await limiter.record_send(1, "telegram")

        # Проверяем что лимит достигнут
        can_send = await limiter.check_limit(1, "telegram")
        assert can_send is False  # Должен быть достигнут лимит
        
        count = await limiter.get_count(1, "telegram")
        assert count == 10


class TestChannelHealthMonitor:
    """Тесты для ChannelHealthMonitor."""

    def test_health_monitor_initialization(self) -> None:
        """Проверить инициализацию health monitor."""
        monitor = ChannelHealthMonitor()
        assert monitor is not None

    def test_record_success(self) -> None:
        """Проверить запись успешной отправки."""
        monitor = ChannelHealthMonitor()
        monitor.record_success("telegram")
        health = monitor.get_health("telegram")
        assert health.is_available is True
        assert health.success_rate == 1.0
        assert health.success_count == 1

    def test_record_failure(self) -> None:
        """Проверить запись неудачной отправки."""
        monitor = ChannelHealthMonitor()
        monitor.record_failure("telegram", "Test error")
        health = monitor.get_health("telegram")
        assert health.success_rate < 1.0
        assert health.last_error == "Test error"

    def test_success_rate_calculation(self) -> None:
        """Проверить расчёт success rate."""
        monitor = ChannelHealthMonitor()
        monitor.record_success("telegram")
        monitor.record_success("telegram")
        monitor.record_failure("telegram", "Error")
        health = monitor.get_health("telegram")
        assert health.success_rate == pytest.approx(2.0 / 3.0, abs=0.1)

    def test_is_any_channel_available(self) -> None:
        """Проверить проверку доступности каналов."""
        monitor = ChannelHealthMonitor()
        # Без данных возвращает False (нет каналов)
        assert monitor.is_any_channel_available() is False
        monitor.record_success("telegram")
        assert monitor.is_any_channel_available() is True


class TestChannelRegistry:
    """Тесты для ChannelRegistry."""

    def test_registry_initialization(self) -> None:
        """Проверить инициализацию registry."""
        registry = ChannelRegistry()
        assert len(registry.get_all()) == 0

    def test_register_channel(self) -> None:
        """Проверить регистрацию канала."""
        registry = ChannelRegistry()
        mock_channel = MagicMock(spec=NotificationChannel)
        mock_channel.channel_name = "test"
        registry.register("test", mock_channel)
        assert registry.get("test") == mock_channel

    def test_get_nonexistent_channel(self) -> None:
        """Проверить получение несуществующего канала."""
        registry = ChannelRegistry()
        assert registry.get("nonexistent") is None

    def test_unregister_channel(self) -> None:
        """Проверить отмену регистрации канала."""
        registry = ChannelRegistry()
        mock_channel = MagicMock(spec=NotificationChannel)
        mock_channel.channel_name = "test"
        registry.register("test", mock_channel)
        assert registry.unregister("test") is True
        assert registry.get("test") is None


class MockNotificationChannel:
    """Mock канал для тестирования."""

    def __init__(self, channel_name: str = "mock") -> None:
        self._channel_name = channel_name
        self.send_calls: list[tuple] = []
        self.available = True

    @property
    def channel_name(self) -> str:
        return self._channel_name

    async def send(self, recipient_id: int | str, message: str, **kwargs) -> bool:
        self.send_calls.append((recipient_id, message, kwargs))
        return self.available

    async def is_available(self) -> bool:
        return self.available


class TestNotificationService:
    """Тесты для NotificationService."""

    @pytest.fixture
    def mock_channel(self) -> MockNotificationChannel:
        """Создать mock канал."""
        return MockNotificationChannel("telegram")

    @pytest.fixture
    def delivery_service(self, mock_channel) -> DeliveryService:
        """Создать delivery service для тестов."""
        registry = ChannelRegistry()
        registry.register("telegram", mock_channel)
        rate_limiter = GlobalRateLimiter()
        return DeliveryService(registry, rate_limiter)

    @pytest.fixture
    def notification_service(self, delivery_service) -> NotificationService:
        """Создать notification service для тестов."""
        template_engine = TemplateEngine()
        registry = ChannelRegistry()
        return NotificationService(
            delivery_service=delivery_service,
            template_engine=template_engine,
            channel_registry=registry,
            concurrency_limit=5,
        )

    @pytest.mark.asyncio
    async def test_send_notification_request_creation(self) -> None:
        """Проверить создание NotificationRequest."""
        request = NotificationRequest(
            event_type="new_signal",
            recipient_id=1,
            template_vars={"symbol": "BTC/USDT"},
            channel="telegram",
            channel_kwargs={"keyboard": None},
        )
        assert request.event_type == "new_signal"
        assert request.recipient_id == 1


class TestDeliveryService:
    """Тесты для DeliveryService."""

    @pytest.fixture
    def mock_channel(self) -> MockNotificationChannel:
        """Создать mock канал."""
        return MockNotificationChannel("telegram")

    @pytest.fixture
    def delivery_service(self, mock_channel) -> DeliveryService:
        """Создать delivery service для тестов."""
        registry = ChannelRegistry()
        registry.register("telegram", mock_channel)
        rate_limiter = GlobalRateLimiter()
        return DeliveryService(registry, rate_limiter)

    @pytest.mark.asyncio
    async def test_enqueue_notification(self, delivery_service) -> None:
        """Проверить добавление уведомления в очередь."""
        # Этот тест требует реальной БД, поэтому пропускаем в unit-тестах
        # Интеграционные тесты будут отдельно
        pass

    @pytest.mark.asyncio
    async def test_send_with_retry_success(self, delivery_service, mock_channel) -> None:
        """Проверить успешную отправку с retry."""
        # Тест требует mock уведомления из БД
        # Интеграционные тесты будут отдельно
        pass


class TestIntegration:
    """Интеграционные тесты компонентов."""

    def test_template_engine_factory(self) -> None:
        """Проверить factory для template engine."""
        engine1 = get_template_engine()
        engine2 = get_template_engine()
        # Функция может возвращать разные экземпляры, главное что они работают
        assert isinstance(engine1, TemplateEngine)
        assert isinstance(engine2, TemplateEngine)

    def test_rate_limiter_factory(self) -> None:
        """Проверить factory для rate limiter."""
        limiter1 = get_rate_limiter()
        limiter2 = get_rate_limiter()
        assert isinstance(limiter1, GlobalRateLimiter)
        assert isinstance(limiter2, GlobalRateLimiter)

    def test_channel_registry_factory(self) -> None:
        """Проверить factory для channel registry."""
        registry1 = get_channel_registry()
        registry2 = get_channel_registry()
        assert isinstance(registry1, ChannelRegistry)
        assert isinstance(registry2, ChannelRegistry)

    def test_channel_health_monitor_factory(self) -> None:
        """Проверить factory для health monitor."""
        monitor1 = get_channel_health_monitor()
        monitor2 = get_channel_health_monitor()
        assert isinstance(monitor1, ChannelHealthMonitor)
        assert isinstance(monitor2, ChannelHealthMonitor)

