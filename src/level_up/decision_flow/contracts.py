"""
Decision Flow контракты.

DecisionFlowResult — финальный результат всего pipeline.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.level_up.data_snapshot.contracts import MarketSnapshot
    from src.level_up.market_regime_gate.contracts import MarketRegimeDecision
    from src.level_up.whale_context.contracts import WhaleContextDecision
    from src.level_up.signal_models.protocols import SignalModelResult
    from src.level_up.risk_engine.contracts import RiskDecision
    from src.level_up.meta_control.contracts import MetaStatus


class DecisionStatus(str, Enum):
    """Финальный статус decision-flow."""
    
    ALLOW = "allow"  # Сценарий разрешён
    LIMIT = "limit"  # Разрешено с ограничениями
    BLOCK = "block"  # Сценарий отменён
    HOLD = "hold"  # Нет сигнала (валидный результат)
    ERROR = "error"  # Ошибка


@dataclass
class DecisionFlowResult:
    """
    Финальный результат Decision Flow.
    
    Содержит:
    - Итоговый статус (ALLOW/LIMIT/BLOCK/HOLD)
    - Результаты каждого уровня
    - Причины для UX
    """
    
    # Финальный статус
    status: DecisionStatus
    
    # Причины (для UX)
    reasons: list[str] = field(default_factory=list)
    
    # На каком уровне остановились
    blocked_at_level: str | None = None
    
    # Результаты каждого уровня
    regime_decision: "MarketRegimeDecision | None" = None
    whale_decision: "WhaleContextDecision | None" = None
    signal_result: "SignalModelResult | None" = None
    risk_decision: "RiskDecision | None" = None
    meta_status: "MetaStatus | None" = None
    
    # Метаданные
    symbol: str = ""
    timeframe: str = ""
    total_time_ms: float = 0.0
    
    @property
    def is_allowed(self) -> bool:
        """Разрешён ли сценарий."""
        return self.status in (DecisionStatus.ALLOW, DecisionStatus.LIMIT)
    
    @property
    def is_blocked(self) -> bool:
        """Заблокирован ли сценарий."""
        return self.status == DecisionStatus.BLOCK
    
    @property
    def is_hold(self) -> bool:
        """HOLD (нет сигнала)."""
        return self.status == DecisionStatus.HOLD
    
    @property
    def has_signal(self) -> bool:
        """Есть ли сигнал."""
        return (
            self.signal_result is not None
            and self.signal_result.candidate is not None
        )
    
    def to_dict(self) -> dict:
        """Преобразовать в словарь."""
        return {
            "status": self.status.value,
            "reasons": self.reasons,
            "blocked_at_level": self.blocked_at_level,
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "total_time_ms": self.total_time_ms,
            "has_signal": self.has_signal,
            # Детали уровней (опционально)
            "regime_allowed": self.regime_decision.allowed if self.regime_decision else None,
            "risk_status": self.risk_decision.status.value if self.risk_decision else None,
        }
    
    @classmethod
    def hold(
        cls,
        reason: str,
        symbol: str = "",
        timeframe: str = "",
        signal_result: "SignalModelResult | None" = None,
    ) -> "DecisionFlowResult":
        """Создать результат HOLD."""
        return cls(
            status=DecisionStatus.HOLD,
            reasons=[reason],
            symbol=symbol,
            timeframe=timeframe,
            signal_result=signal_result,
        )
    
    @classmethod
    def block(
        cls,
        reasons: list[str],
        level: str,
        symbol: str = "",
        timeframe: str = "",
        **level_results,
    ) -> "DecisionFlowResult":
        """Создать результат BLOCK."""
        return cls(
            status=DecisionStatus.BLOCK,
            reasons=reasons,
            blocked_at_level=level,
            symbol=symbol,
            timeframe=timeframe,
            **level_results,
        )
    
    @classmethod
    def allow(
        cls,
        symbol: str = "",
        timeframe: str = "",
        **level_results,
    ) -> "DecisionFlowResult":
        """Создать результат ALLOW."""
        return cls(
            status=DecisionStatus.ALLOW,
            symbol=symbol,
            timeframe=timeframe,
            **level_results,
        )
    
    @classmethod
    def limit(
        cls,
        reasons: list[str],
        symbol: str = "",
        timeframe: str = "",
        **level_results,
    ) -> "DecisionFlowResult":
        """Создать результат LIMIT."""
        return cls(
            status=DecisionStatus.LIMIT,
            reasons=reasons,
            symbol=symbol,
            timeframe=timeframe,
            **level_results,
        )

