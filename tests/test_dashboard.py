"""
Тесты для Dashboard модуля.

Тестирует:
- DashboardSnapshot контракт
- DashboardBuilder сборку
- DashboardRenderer рендеринг (beginner/advanced/pro)
"""
from __future__ import annotations

from datetime import datetime, UTC
from unittest.mock import MagicMock, patch
import pytest

from src.level_up.dashboard.contracts import (
    DashboardSnapshot,
    DashboardStatus,
    TransitionInfo,
)
from src.level_up.dashboard.builder import DashboardBuilder
from src.level_up.dashboard.renderer import (
    DashboardRenderer,
    DashboardRenderConfig,
    render_config_for_level,
    render_dashboard_beginner,
    render_dashboard_advanced,
    render_dashboard_pro,
)


# ============ DashboardSnapshot Contract Tests ============


class TestDashboardSnapshot:
    """Тесты для DashboardSnapshot."""
    
    def test_create_ok(self):
        """Тест создания OK dashboard."""
        dashboard = DashboardSnapshot.create_ok(
            symbol="BTC/USDT",
            timeframe="1h",
            exchange="binance",
            market_type="usdt_m",
            regime_trend="up",
            regime_volatility="medium",
        )
        
        assert dashboard.status == DashboardStatus.OK
        assert dashboard.is_trading_allowed
        assert not dashboard.has_restrictions
        assert dashboard.regime_allowed
        assert dashboard.regime_trend == "up"
        assert dashboard.regime_volatility == "medium"
    
    def test_create_blocked(self):
        """Тест создания BLOCKED dashboard."""
        dashboard = DashboardSnapshot.create_blocked(
            symbol="BTC/USDT",
            timeframe="1h",
            exchange="binance",
            market_type="usdt_m",
            reason="Рынок во флэте",
            regime_block_reasons=["Рынок во флэте (нет тренда)"],
        )
        
        assert dashboard.status == DashboardStatus.BLOCKED
        assert not dashboard.is_trading_allowed
        assert not dashboard.regime_allowed
        assert len(dashboard.all_block_reasons) > 0
    
    def test_to_dict(self):
        """Тест сериализации в словарь."""
        dashboard = DashboardSnapshot.create_ok(
            symbol="ETH/USDT",
            timeframe="4h",
            exchange="bybit",
            market_type="spot",
        )
        
        d = dashboard.to_dict()
        
        assert d["symbol"] == "ETH/USDT"
        assert d["timeframe"] == "4h"
        assert d["status"] == "ok"
        assert "regime" in d
        assert "whale" in d
        assert "meta" in d
    
    def test_transition_info(self):
        """Тест TransitionInfo."""
        transition = TransitionInfo(
            detected=True,
            reasons=["Резкий рост волатильности", "Пересечение EMA"],
        )
        
        d = transition.to_dict()
        
        assert d["detected"] is True
        assert len(d["reasons"]) == 2
    
    def test_restrictions(self):
        """Тест ограничений."""
        dashboard = DashboardSnapshot(
            symbol="BTC/USDT",
            timeframe="1h",
            exchange="binance",
            market_type="usdt_m",
            status=DashboardStatus.CAUTION,
            status_reason="Только спот",
            regime_allowed=True,
            regime_spot_only=True,
            regime_reduced_size=True,
        )
        
        assert dashboard.has_restrictions
        restrictions = dashboard.all_restriction_reasons
        assert "Только спот (без фьючерсов)" in restrictions
        assert "Рекомендован уменьшенный размер позиции" in restrictions
    
    def test_whale_block(self):
        """Тест блокировки от whale."""
        dashboard = DashboardSnapshot(
            symbol="BTC/USDT",
            timeframe="1h",
            exchange="binance",
            market_type="usdt_m",
            status=DashboardStatus.BLOCKED,
            status_reason="Высокий риск от китов",
            regime_allowed=True,
            whale_enabled=True,
            whale_risk="high",
            whale_should_block=True,
            whale_reasons=["Экстремальный funding rate"],
        )
        
        assert not dashboard.is_trading_allowed
        assert "Экстремальный funding rate" in dashboard.all_block_reasons
    
    def test_meta_disabled(self):
        """Тест отключенной модели."""
        dashboard = DashboardSnapshot(
            symbol="BTC/USDT",
            timeframe="1h",
            exchange="binance",
            market_type="usdt_m",
            status=DashboardStatus.BLOCKED,
            status_reason="Модель на cooldown",
            regime_allowed=True,
            meta_enabled=False,
            meta_health="cooldown",
            meta_cooldown_hours=24,
            meta_reason="Серия ошибок",
        )
        
        assert not dashboard.is_trading_allowed
        assert "Серия ошибок" in dashboard.all_block_reasons


# ============ DashboardBuilder Tests ============


class TestDashboardBuilder:
    """Тесты для DashboardBuilder."""
    
    @pytest.fixture
    def mock_snapshot(self):
        """Мок MarketSnapshot."""
        import pandas as pd
        from src.config import MarketType
        
        snapshot = MagicMock()
        snapshot.symbol = "BTC/USDT"
        snapshot.timeframe = "1h"
        snapshot.exchange = "binance"
        snapshot.market_type = "usdt_m"
        snapshot.timestamp = datetime.now(UTC)
        snapshot.has_regime = True
        snapshot.has_futures_data = True
        snapshot.ohlcv_df = pd.DataFrame({
            "open": [100.0] * 200,
            "high": [101.0] * 200,
            "low": [99.0] * 200,
            "close": [100.5] * 200,
            "volume": [1000.0] * 200,
        })
        snapshot.funding_rate_last = None
        snapshot.open_interest_last = None
        
        # RegimeSnapshot mock
        regime_snapshot = MagicMock()
        regime_snapshot.trend.value = "up"
        regime_snapshot.volatility.value = "medium"
        regime_snapshot.adx = 30.0
        regime_snapshot.atr_percentile = 50.0
        snapshot.regime_snapshot = regime_snapshot
        
        return snapshot
    
    @patch("src.level_up.dashboard.builder.get_settings")
    def test_build_ok(self, mock_settings, mock_snapshot):
        """Тест сборки OK dashboard."""
        settings = MagicMock()
        settings.level_up_transition_filter_enabled = False
        settings.level_up_whale_context_lite_enabled = False
        mock_settings.return_value = settings
        
        builder = DashboardBuilder()
        dashboard = builder.build(mock_snapshot)
        
        assert dashboard.symbol == "BTC/USDT"
        assert dashboard.timeframe == "1h"
        assert dashboard.regime_allowed
    
    @patch("src.level_up.dashboard.builder.get_settings")
    def test_build_blocked_regime(self, mock_settings):
        """Тест сборки dashboard с заблокированным режимом."""
        settings = MagicMock()
        settings.level_up_transition_filter_enabled = False
        settings.level_up_whale_context_lite_enabled = False
        mock_settings.return_value = settings
        
        # Мок snapshot без regime
        snapshot = MagicMock()
        snapshot.symbol = "ETH/USDT"
        snapshot.timeframe = "4h"
        snapshot.exchange = "binance"
        snapshot.market_type = "usdt_m"
        snapshot.timestamp = datetime.now(UTC)
        snapshot.has_regime = False
        snapshot.regime_snapshot = None
        snapshot.ohlcv_df = None
        
        builder = DashboardBuilder()
        dashboard = builder.build(snapshot)
        
        assert not dashboard.regime_allowed
        assert dashboard.status == DashboardStatus.BLOCKED


# ============ DashboardRenderer Tests ============


class TestDashboardRenderer:
    """Тесты для DashboardRenderer."""
    
    @pytest.fixture
    def ok_dashboard(self):
        """OK dashboard для тестов."""
        return DashboardSnapshot.create_ok(
            symbol="BTC/USDT",
            timeframe="1h",
            exchange="binance",
            market_type="usdt_m",
            regime_trend="up",
            regime_volatility="medium",
        )
    
    @pytest.fixture
    def blocked_dashboard(self):
        """BLOCKED dashboard для тестов."""
        return DashboardSnapshot.create_blocked(
            symbol="ETH/USDT",
            timeframe="4h",
            exchange="bybit",
            market_type="spot",
            reason="Рынок во флэте",
            regime_block_reasons=["Рынок во флэте (нет тренда)"],
        )
    
    def test_render_config_for_level_beginner(self):
        """Тест конфигурации для beginner."""
        config = render_config_for_level("beginner")
        
        assert not config.show_regime_details
        assert not config.show_whale_details
        assert not config.show_meta_details
        assert config.show_reasons
    
    def test_render_config_for_level_advanced(self):
        """Тест конфигурации для advanced."""
        config = render_config_for_level("advanced")
        
        assert config.show_regime_details
        assert config.show_whale_details
        assert not config.show_meta_details
        assert config.show_transition
    
    def test_render_config_for_level_pro(self):
        """Тест конфигурации для pro."""
        config = render_config_for_level("pro")
        
        assert config.show_regime_details
        assert config.show_whale_details
        assert config.show_meta_details
        assert config.show_transition
    
    def test_render_beginner(self, ok_dashboard):
        """Тест рендеринга для beginner."""
        text = render_dashboard_beginner(ok_dashboard)
        
        assert "BTC/USDT" in text
        assert "Статус" in text
        assert "Режим рынка" in text
        # Beginner не видит детали
        assert "Тренд:" not in text
    
    def test_render_advanced(self, ok_dashboard):
        """Тест рендеринга для advanced."""
        text = render_dashboard_advanced(ok_dashboard)
        
        assert "BTC/USDT" in text
        assert "Статус" in text
        # Advanced видит детали режима
        assert "Тренд" in text or "Волатильность" in text
    
    def test_render_pro(self, ok_dashboard):
        """Тест рендеринга для pro."""
        text = render_dashboard_pro(ok_dashboard)
        
        assert "BTC/USDT" in text
        assert "Статус" in text
    
    def test_render_blocked(self, blocked_dashboard):
        """Тест рендеринга заблокированного dashboard."""
        text = render_dashboard_beginner(blocked_dashboard)
        
        assert "ETH/USDT" in text
        assert "🔴" in text  # BLOCKED emoji
        assert "заблокирована" in text.lower() or "флэте" in text.lower()
    
    def test_render_with_transition(self):
        """Тест рендеринга с transition."""
        dashboard = DashboardSnapshot(
            symbol="BTC/USDT",
            timeframe="1h",
            exchange="binance",
            market_type="usdt_m",
            status=DashboardStatus.CAUTION,
            status_reason="Смена режима",
            regime_allowed=True,
            transition=TransitionInfo(
                detected=True,
                reasons=["Резкий рост ATR", "Пересечение EMA"],
            ),
        )
        
        config = render_config_for_level("advanced")
        renderer = DashboardRenderer(config)
        text = renderer.render(dashboard)
        
        assert "Смена режима" in text
    
    def test_render_with_whale(self):
        """Тест рендеринга с whale context."""
        dashboard = DashboardSnapshot(
            symbol="BTC/USDT",
            timeframe="1h",
            exchange="binance",
            market_type="usdt_m",
            status=DashboardStatus.CAUTION,
            status_reason="Повышенный риск",
            regime_allowed=True,
            whale_enabled=True,
            whale_risk="medium",
            whale_bias="bearish",
            whale_reasons=["Высокий funding rate"],
        )
        
        config = render_config_for_level("pro")
        renderer = DashboardRenderer(config)
        text = renderer.render(dashboard)
        
        assert "Whale" in text
        assert "Риск" in text
    
    def test_render_with_meta(self):
        """Тест рендеринга с meta control."""
        dashboard = DashboardSnapshot(
            symbol="BTC/USDT",
            timeframe="1h",
            exchange="binance",
            market_type="usdt_m",
            status=DashboardStatus.OK,
            status_reason="OK",
            regime_allowed=True,
            meta_enabled=True,
            meta_health="healthy",
            meta_win_rate=0.65,
            meta_drawdown=5.5,
        )
        
        config = render_config_for_level("pro")
        renderer = DashboardRenderer(config)
        text = renderer.render(dashboard)
        
        assert "Модель" in text
        assert "Win Rate" in text or "65%" in text

