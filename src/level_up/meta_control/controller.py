"""
MetaController — контроллер здоровья системы.

Отслеживает:
- Серию ошибок (error streak)
- Win rate за последние N сделок
- Drawdown
- Expectancy

Может:
- Включить cooldown (временно отключить модель)
- Включить kill-switch (полностью отключить)
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, UTC
from typing import TYPE_CHECKING

from src.config import get_logger, get_settings
from src.level_up.meta_control.contracts import (
    MetaStatus,
    ModelHealthStatus,
)

if TYPE_CHECKING:
    pass

logger = get_logger(__name__)


@dataclass
class MetaControllerConfig:
    """Конфигурация MetaController."""
    
    # Порог серии ошибок для cooldown
    error_streak_cooldown: int = 5
    error_streak_cooldown_hours: int = 24
    
    # Порог для kill-switch
    error_streak_killswitch: int = 10
    
    # Порог win rate для cooldown
    min_win_rate: float = 0.35
    min_trades_for_winrate: int = 20
    win_rate_cooldown_hours: int = 48
    
    # Порог drawdown для cooldown
    max_drawdown_pct: float = 15.0
    drawdown_cooldown_hours: int = 72
    
    # Порог expectancy
    min_expectancy: float = -0.5  # Отрицательное ожидание
    expectancy_cooldown_hours: int = 48
    
    @classmethod
    def from_settings(cls) -> "MetaControllerConfig":
        """Создать из настроек."""
        # Пока используем дефолты
        return cls()


class MetaController:
    """
    Контроллер Meta Control.
    
    Принимает решение о здоровье модели на основе:
    1. Серии ошибок
    2. Win rate
    3. Drawdown
    4. Expectancy
    """
    
    def __init__(self, config: MetaControllerConfig | None = None) -> None:
        self.config = config or MetaControllerConfig.from_settings()
        
        # Внутреннее состояние (в памяти)
        # В проде это должно быть в БД/Redis
        self._model_states: dict[str, MetaStatus] = {}
        self._error_streaks: dict[str, int] = {}
        self._cooldowns: dict[str, datetime] = {}
        self._disabled: set[str] = set()
    
    def check_model(
        self,
        model_id: str,
        recent_trades: list[dict] | None = None,
    ) -> MetaStatus:
        """
        Проверить статус модели.
        
        Args:
            model_id: идентификатор модели
            recent_trades: последние сделки (для расчёта метрик)
            
        Returns:
            MetaStatus
        """
        # 1. Проверка kill-switch
        if model_id in self._disabled:
            reason = self._model_states.get(model_id, MetaStatus.disabled(model_id, "Manually disabled"))
            return reason
        
        # 2. Проверка cooldown
        if model_id in self._cooldowns:
            cooldown_until = self._cooldowns[model_id]
            if datetime.now(UTC) < cooldown_until:
                remaining_hours = int((cooldown_until - datetime.now(UTC)).total_seconds() / 3600)
                return MetaStatus(
                    model_id=model_id,
                    health=ModelHealthStatus.COOLDOWN,
                    is_enabled=False,
                    cooldown_until=cooldown_until,
                    cooldown_hours=remaining_hours,
                    reason=self._model_states.get(model_id, MetaStatus.healthy(model_id)).reason,
                )
            else:
                # Cooldown истёк
                del self._cooldowns[model_id]
                self._error_streaks.pop(model_id, None)
        
        # 3. Проверка серии ошибок
        error_streak = self._error_streaks.get(model_id, 0)
        
        if error_streak >= self.config.error_streak_killswitch:
            status = MetaStatus.disabled(
                model_id=model_id,
                reason=f"Серия ошибок: {error_streak} подряд (kill-switch)",
            )
            self._disabled.add(model_id)
            self._model_states[model_id] = status
            logger.warning(f"MetaControl: DISABLED {model_id} - {status.reason}")
            return status
        
        if error_streak >= self.config.error_streak_cooldown:
            status = MetaStatus.cooldown(
                model_id=model_id,
                hours=self.config.error_streak_cooldown_hours,
                reason=f"Серия ошибок: {error_streak} подряд",
                error_streak=error_streak,
            )
            self._cooldowns[model_id] = status.cooldown_until  # type: ignore
            self._model_states[model_id] = status
            logger.warning(f"MetaControl: COOLDOWN {model_id} - {status.reason}")
            return status
        
        # 4. Анализ recent_trades (если есть)
        if recent_trades and len(recent_trades) >= self.config.min_trades_for_winrate:
            win_rate, expectancy, drawdown = self._calculate_metrics(recent_trades)
            
            # Проверка win rate
            if win_rate < self.config.min_win_rate:
                status = MetaStatus.cooldown(
                    model_id=model_id,
                    hours=self.config.win_rate_cooldown_hours,
                    reason=f"Низкий win rate: {win_rate:.0%} < {self.config.min_win_rate:.0%}",
                )
                self._cooldowns[model_id] = status.cooldown_until  # type: ignore
                self._model_states[model_id] = status
                logger.warning(f"MetaControl: COOLDOWN {model_id} - {status.reason}")
                return status
            
            # Проверка drawdown
            if drawdown > self.config.max_drawdown_pct:
                status = MetaStatus.cooldown(
                    model_id=model_id,
                    hours=self.config.drawdown_cooldown_hours,
                    reason=f"Высокий drawdown: {drawdown:.1f}% > {self.config.max_drawdown_pct:.1f}%",
                )
                self._cooldowns[model_id] = status.cooldown_until  # type: ignore
                self._model_states[model_id] = status
                logger.warning(f"MetaControl: COOLDOWN {model_id} - {status.reason}")
                return status
            
            # Проверка expectancy
            if expectancy < self.config.min_expectancy:
                status = MetaStatus.cooldown(
                    model_id=model_id,
                    hours=self.config.expectancy_cooldown_hours,
                    reason=f"Отрицательное ожидание: {expectancy:.2f}",
                )
                self._cooldowns[model_id] = status.cooldown_until  # type: ignore
                self._model_states[model_id] = status
                logger.warning(f"MetaControl: COOLDOWN {model_id} - {status.reason}")
                return status
            
            # Всё OK
            return MetaStatus(
                model_id=model_id,
                health=ModelHealthStatus.HEALTHY,
                is_enabled=True,
                win_rate=win_rate,
                expectancy=expectancy,
                drawdown_pct=drawdown,
                recent_trades_count=len(recent_trades),
            )
        
        # Нет данных для анализа → считаем здоровой
        return MetaStatus.healthy(model_id)
    
    def record_error(self, model_id: str) -> None:
        """Записать ошибку модели."""
        self._error_streaks[model_id] = self._error_streaks.get(model_id, 0) + 1
        logger.debug(f"MetaControl: error streak for {model_id} = {self._error_streaks[model_id]}")
    
    def record_success(self, model_id: str) -> None:
        """Записать успех модели (сбрасывает серию ошибок)."""
        if model_id in self._error_streaks:
            del self._error_streaks[model_id]
    
    def enable_model(self, model_id: str) -> None:
        """Принудительно включить модель."""
        self._disabled.discard(model_id)
        self._cooldowns.pop(model_id, None)
        self._error_streaks.pop(model_id, None)
        logger.info(f"MetaControl: manually enabled {model_id}")
    
    def disable_model(self, model_id: str, reason: str = "Manual disable") -> None:
        """Принудительно отключить модель (kill-switch)."""
        self._disabled.add(model_id)
        self._model_states[model_id] = MetaStatus.disabled(model_id, reason)
        logger.warning(f"MetaControl: manually disabled {model_id} - {reason}")
    
    def _calculate_metrics(
        self, trades: list[dict]
    ) -> tuple[float, float, float]:
        """
        Рассчитать метрики по сделкам.
        
        Returns:
            (win_rate, expectancy, max_drawdown_pct)
        """
        if not trades:
            return 0.0, 0.0, 0.0
        
        wins = 0
        total_pnl = 0.0
        pnl_list = []
        
        for trade in trades:
            pnl = trade.get("pnl_pct", 0.0)
            pnl_list.append(pnl)
            total_pnl += pnl
            if pnl > 0:
                wins += 1
        
        win_rate = wins / len(trades) if trades else 0.0
        expectancy = total_pnl / len(trades) if trades else 0.0
        
        # Расчёт max drawdown
        max_drawdown = 0.0
        peak = 0.0
        cumulative = 0.0
        
        for pnl in pnl_list:
            cumulative += pnl
            if cumulative > peak:
                peak = cumulative
            drawdown = peak - cumulative
            if drawdown > max_drawdown:
                max_drawdown = drawdown
        
        return win_rate, expectancy, max_drawdown

