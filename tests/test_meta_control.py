"""
Тесты для MetaControl.

Проверяют:
- Серия ошибок → cooldown
- Kill-switch
- Win rate → cooldown
- Drawdown → cooldown
"""
from __future__ import annotations

import pytest

from src.level_up.meta_control.contracts import MetaStatus, ModelHealthStatus
from src.level_up.meta_control.controller import MetaController, MetaControllerConfig


class TestMetaStatusContract:
    """Тесты контракта MetaStatus."""
    
    def test_healthy_factory(self) -> None:
        """Тест: фабрика healthy."""
        status = MetaStatus.healthy("trend_continuation", win_rate=0.6)
        
        assert status.health == ModelHealthStatus.HEALTHY
        assert status.is_enabled
        assert not status.should_skip
    
    def test_cooldown_factory(self) -> None:
        """Тест: фабрика cooldown."""
        status = MetaStatus.cooldown(
            model_id="trend_continuation",
            hours=24,
            reason="Error streak: 5",
            error_streak=5,
        )
        
        assert status.health == ModelHealthStatus.COOLDOWN
        assert not status.is_enabled
        assert status.should_skip
        assert status.cooldown_hours == 24
    
    def test_disabled_factory(self) -> None:
        """Тест: фабрика disabled (kill-switch)."""
        status = MetaStatus.disabled(
            model_id="trend_continuation",
            reason="Manually disabled",
        )
        
        assert status.health == ModelHealthStatus.DISABLED
        assert not status.is_enabled
        assert status.should_skip


class TestMetaController:
    """Тесты MetaController."""
    
    def test_healthy_by_default(self) -> None:
        """Тест: модель здорова по умолчанию."""
        controller = MetaController()
        status = controller.check_model("trend_continuation")
        
        assert status.health == ModelHealthStatus.HEALTHY
        assert status.is_enabled
    
    def test_error_streak_cooldown(self) -> None:
        """Тест: cooldown после серии ошибок."""
        config = MetaControllerConfig(
            error_streak_cooldown=3,
            error_streak_cooldown_hours=12,
        )
        controller = MetaController(config)
        
        # Записываем 3 ошибки
        for _ in range(3):
            controller.record_error("test_model")
        
        status = controller.check_model("test_model")
        
        assert status.health == ModelHealthStatus.COOLDOWN
        assert status.should_skip
        assert "ошибок" in status.reason.lower()
    
    def test_error_streak_killswitch(self) -> None:
        """Тест: kill-switch после большой серии ошибок."""
        config = MetaControllerConfig(
            error_streak_cooldown=3,
            error_streak_killswitch=5,
        )
        controller = MetaController(config)
        
        # Записываем 5 ошибок
        for _ in range(5):
            controller.record_error("test_model")
        
        status = controller.check_model("test_model")
        
        assert status.health == ModelHealthStatus.DISABLED
        assert status.should_skip
    
    def test_success_resets_error_streak(self) -> None:
        """Тест: успех сбрасывает серию ошибок."""
        config = MetaControllerConfig(error_streak_cooldown=5)
        controller = MetaController(config)
        
        # Записываем 3 ошибки
        for _ in range(3):
            controller.record_error("test_model")
        
        # Успех
        controller.record_success("test_model")
        
        # Ещё 3 ошибки (всего должно быть 3, не 6)
        for _ in range(3):
            controller.record_error("test_model")
        
        status = controller.check_model("test_model")
        
        # Не должно быть cooldown (3 < 5)
        assert status.health == ModelHealthStatus.HEALTHY
    
    def test_low_win_rate_cooldown(self) -> None:
        """Тест: cooldown при низком win rate."""
        config = MetaControllerConfig(
            min_win_rate=0.40,
            min_trades_for_winrate=5,
            win_rate_cooldown_hours=24,
        )
        controller = MetaController(config)
        
        # 5 сделок, 1 win (20% < 40%)
        trades = [
            {"pnl_pct": 5.0},   # win
            {"pnl_pct": -2.0},  # loss
            {"pnl_pct": -3.0},  # loss
            {"pnl_pct": -1.5},  # loss
            {"pnl_pct": -2.5},  # loss
        ]
        
        status = controller.check_model("test_model", recent_trades=trades)
        
        assert status.health == ModelHealthStatus.COOLDOWN
        assert "win rate" in status.reason.lower()
    
    def test_high_drawdown_cooldown(self) -> None:
        """Тест: cooldown при высоком drawdown."""
        config = MetaControllerConfig(
            max_drawdown_pct=10.0,
            min_trades_for_winrate=5,
            drawdown_cooldown_hours=48,
        )
        controller = MetaController(config)
        
        # Сделки с большим drawdown
        trades = [
            {"pnl_pct": 5.0},
            {"pnl_pct": -8.0},
            {"pnl_pct": -5.0},
            {"pnl_pct": -4.0},
            {"pnl_pct": 2.0},
        ]
        
        status = controller.check_model("test_model", recent_trades=trades)
        
        assert status.health == ModelHealthStatus.COOLDOWN
        assert "drawdown" in status.reason.lower()
    
    def test_manual_disable(self) -> None:
        """Тест: ручное отключение модели."""
        controller = MetaController()
        
        controller.disable_model("test_model", reason="Manual test")
        
        status = controller.check_model("test_model")
        
        assert status.health == ModelHealthStatus.DISABLED
        assert status.should_skip
    
    def test_manual_enable(self) -> None:
        """Тест: ручное включение модели."""
        controller = MetaController()
        
        # Отключаем
        controller.disable_model("test_model")
        
        # Включаем
        controller.enable_model("test_model")
        
        status = controller.check_model("test_model")
        
        assert status.health == ModelHealthStatus.HEALTHY
        assert status.is_enabled

