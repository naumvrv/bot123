"""
Dashboard контракты.

DashboardSnapshot — агрегированный снимок состояния рынка для отображения.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, UTC
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.level_up.market_regime_gate.contracts import MarketRegimeDecision
    from src.level_up.whale_context.contracts import WhaleContextDecision
    from src.level_up.meta_control.contracts import MetaStatus


class DashboardStatus(str, Enum):
    """Общий статус dashboard."""
    
    OK = "ok"  # Всё хорошо, торговля разрешена
    CAUTION = "caution"  # Осторожность (есть ограничения)
    BLOCKED = "blocked"  # Торговля заблокирована


@dataclass(frozen=True)
class TransitionInfo:
    """Информация о transition (смене режима)."""
    
    detected: bool = False
    reasons: list[str] = field(default_factory=list)
    
    def to_dict(self) -> dict:
        return {
            "detected": self.detected,
            "reasons": self.reasons,
        }


@dataclass(frozen=True)
class DashboardSnapshot:
    """
    Агрегированный снимок состояния рынка для Dashboard.
    
    Собирает информацию из всех уровней decision-flow
    и предоставляет единый интерфейс для рендеринга.
    """
    
    # Метаданные
    symbol: str
    timeframe: str
    exchange: str
    market_type: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
    
    # Общий статус
    status: DashboardStatus = DashboardStatus.OK
    status_reason: str = ""
    
    # Market Regime
    regime_allowed: bool = True
    regime_trend: str | None = None  # UP/DOWN/RANGE
    regime_volatility: str | None = None  # LOW/MEDIUM/HIGH
    regime_block_reasons: list[str] = field(default_factory=list)
    regime_spot_only: bool = False
    regime_reduced_size: bool = False
    
    # Transition Filter
    transition: TransitionInfo = field(default_factory=TransitionInfo)
    
    # Whale Context
    whale_enabled: bool = False
    whale_risk: str = "unknown"  # low/medium/high/unknown
    whale_bias: str = "neutral"  # bullish/bearish/neutral
    whale_reasons: list[str] = field(default_factory=list)
    whale_should_block: bool = False
    
    # Meta Control
    meta_enabled: bool = True
    meta_health: str = "healthy"  # healthy/degraded/cooldown/disabled
    meta_cooldown_hours: int = 0
    meta_reason: str = ""
    meta_win_rate: float = 0.0
    meta_drawdown: float = 0.0
    
    @property
    def is_trading_allowed(self) -> bool:
        """Разрешена ли торговля."""
        return (
            self.regime_allowed
            and not self.whale_should_block
            and self.meta_enabled
            and self.status != DashboardStatus.BLOCKED
        )
    
    @property
    def has_restrictions(self) -> bool:
        """Есть ли ограничения."""
        return self.regime_spot_only or self.regime_reduced_size
    
    @property
    def all_block_reasons(self) -> list[str]:
        """Все причины блокировки."""
        reasons = []
        reasons.extend(self.regime_block_reasons)
        if self.transition.detected:
            reasons.extend(self.transition.reasons)
        if self.whale_should_block:
            reasons.extend(self.whale_reasons)
        if not self.meta_enabled and self.meta_reason:
            reasons.append(self.meta_reason)
        return reasons
    
    @property
    def all_restriction_reasons(self) -> list[str]:
        """Все причины ограничений."""
        reasons = []
        if self.regime_spot_only:
            reasons.append("Только спот (без фьючерсов)")
        if self.regime_reduced_size:
            reasons.append("Рекомендован уменьшенный размер позиции")
        if self.whale_risk == "medium":
            reasons.extend(self.whale_reasons)
        return reasons
    
    def to_dict(self) -> dict:
        """Преобразовать в словарь."""
        return {
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "exchange": self.exchange,
            "market_type": self.market_type,
            "timestamp": self.timestamp.isoformat(),
            "status": self.status.value,
            "status_reason": self.status_reason,
            "is_trading_allowed": self.is_trading_allowed,
            "has_restrictions": self.has_restrictions,
            "regime": {
                "allowed": self.regime_allowed,
                "trend": self.regime_trend,
                "volatility": self.regime_volatility,
                "block_reasons": self.regime_block_reasons,
                "spot_only": self.regime_spot_only,
                "reduced_size": self.regime_reduced_size,
            },
            "transition": self.transition.to_dict(),
            "whale": {
                "enabled": self.whale_enabled,
                "risk": self.whale_risk,
                "bias": self.whale_bias,
                "reasons": self.whale_reasons,
                "should_block": self.whale_should_block,
            },
            "meta": {
                "enabled": self.meta_enabled,
                "health": self.meta_health,
                "cooldown_hours": self.meta_cooldown_hours,
                "reason": self.meta_reason,
                "win_rate": self.meta_win_rate,
                "drawdown": self.meta_drawdown,
            },
        }
    
    @classmethod
    def create_ok(
        cls,
        symbol: str,
        timeframe: str,
        exchange: str,
        market_type: str,
        regime_trend: str | None = None,
        regime_volatility: str | None = None,
    ) -> "DashboardSnapshot":
        """Создать OK dashboard."""
        return cls(
            symbol=symbol,
            timeframe=timeframe,
            exchange=exchange,
            market_type=market_type,
            status=DashboardStatus.OK,
            status_reason="Торговля разрешена",
            regime_allowed=True,
            regime_trend=regime_trend,
            regime_volatility=regime_volatility,
        )
    
    @classmethod
    def create_blocked(
        cls,
        symbol: str,
        timeframe: str,
        exchange: str,
        market_type: str,
        reason: str,
        regime_block_reasons: list[str] | None = None,
    ) -> "DashboardSnapshot":
        """Создать BLOCKED dashboard."""
        return cls(
            symbol=symbol,
            timeframe=timeframe,
            exchange=exchange,
            market_type=market_type,
            status=DashboardStatus.BLOCKED,
            status_reason=reason,
            regime_allowed=False,
            regime_block_reasons=regime_block_reasons or [reason],
        )

