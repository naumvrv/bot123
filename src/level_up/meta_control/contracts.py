"""
Meta Control контракты.

MetaStatus — статус здоровья модели.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, UTC, timedelta
from enum import Enum


class ModelHealthStatus(str, Enum):
    """Статус здоровья модели."""
    
    HEALTHY = "healthy"  # Модель работает нормально
    DEGRADED = "degraded"  # Ухудшение статистики
    COOLDOWN = "cooldown"  # Временно отключена
    DISABLED = "disabled"  # Полностью отключена (kill-switch)


@dataclass(frozen=True)
class MetaStatus:
    """
    Статус Meta Control для модели.
    
    Отвечает на вопрос: МОЖНО ЛИ СЕЙЧАС ДОВЕРЯТЬ ЭТОЙ МОДЕЛИ?
    """
    
    # Идентификатор модели
    model_id: str
    
    # Статус
    health: ModelHealthStatus
    
    # Включена ли модель
    is_enabled: bool
    
    # Cooldown (если есть)
    cooldown_until: datetime | None = None
    cooldown_hours: int = 0
    
    # Причина текущего статуса
    reason: str = ""
    
    # Метрики (для PRO)
    recent_trades_count: int = 0
    win_rate: float = 0.0
    expectancy: float = 0.0  # Математическое ожидание
    drawdown_pct: float = 0.0  # Текущий drawdown в %
    error_streak: int = 0  # Серия ошибок подряд
    
    @property
    def should_skip(self) -> bool:
        """Нужно ли пропустить модель."""
        return not self.is_enabled or self.health in (
            ModelHealthStatus.COOLDOWN,
            ModelHealthStatus.DISABLED,
        )
    
    @property
    def is_on_cooldown(self) -> bool:
        """На cooldown ли модель."""
        if self.cooldown_until is None:
            return False
        return datetime.now(UTC) < self.cooldown_until
    
    def get_cooldown_remaining(self) -> timedelta | None:
        """Получить оставшееся время cooldown."""
        if self.cooldown_until is None:
            return None
        remaining = self.cooldown_until - datetime.now(UTC)
        return remaining if remaining.total_seconds() > 0 else None
    
    def to_dict(self) -> dict:
        """Преобразовать в словарь."""
        return {
            "model_id": self.model_id,
            "health": self.health.value,
            "is_enabled": self.is_enabled,
            "cooldown_until": self.cooldown_until.isoformat() if self.cooldown_until else None,
            "cooldown_hours": self.cooldown_hours,
            "reason": self.reason,
            "recent_trades_count": self.recent_trades_count,
            "win_rate": self.win_rate,
            "expectancy": self.expectancy,
            "drawdown_pct": self.drawdown_pct,
            "error_streak": self.error_streak,
            "should_skip": self.should_skip,
        }
    
    @classmethod
    def healthy(cls, model_id: str, win_rate: float = 0.0) -> "MetaStatus":
        """Создать статус HEALTHY."""
        return cls(
            model_id=model_id,
            health=ModelHealthStatus.HEALTHY,
            is_enabled=True,
            win_rate=win_rate,
        )
    
    @classmethod
    def cooldown(
        cls,
        model_id: str,
        hours: int,
        reason: str,
        error_streak: int = 0,
    ) -> "MetaStatus":
        """Создать статус COOLDOWN."""
        cooldown_until = datetime.now(UTC) + timedelta(hours=hours)
        return cls(
            model_id=model_id,
            health=ModelHealthStatus.COOLDOWN,
            is_enabled=False,
            cooldown_until=cooldown_until,
            cooldown_hours=hours,
            reason=reason,
            error_streak=error_streak,
        )
    
    @classmethod
    def disabled(cls, model_id: str, reason: str) -> "MetaStatus":
        """Создать статус DISABLED (kill-switch)."""
        return cls(
            model_id=model_id,
            health=ModelHealthStatus.DISABLED,
            is_enabled=False,
            reason=reason,
        )

