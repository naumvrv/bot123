"""
Risk Engine контракты.

RiskDecision — итоговое решение о допуске сделки.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class RiskDecisionStatus(str, Enum):
    """Статус решения Risk Engine."""
    
    ALLOW = "allow"  # Сценарий разрешён
    LIMIT = "limit"  # Разрешено с ограничениями
    BLOCK = "block"  # Сценарий отменён


class RiskLimit(str, Enum):
    """Типы ограничений при LIMIT."""
    
    SPOT_ONLY = "spot_only"  # Только спот
    REDUCED_SIZE = "reduced_size"  # Уменьшенный размер
    NO_LEVERAGE = "no_leverage"  # Без плеча
    MAX_LEVERAGE_2X = "max_leverage_2x"  # Максимум 2x


@dataclass(frozen=True)
class RiskDecision:
    """
    Решение Risk Engine.
    
    Отвечает на вопрос: МОЖЕМ ЛИ МЫ СЕБЕ ПОЗВОЛИТЬ ЭТУ СДЕЛКУ?
    """
    
    # Статус решения
    status: RiskDecisionStatus
    
    # Причины (для UX и логов)
    reasons: list[str] = field(default_factory=list)
    
    # Ограничения (при status=LIMIT)
    limits: list[RiskLimit] = field(default_factory=list)
    
    # Детали проверок
    confidence_ok: bool = True
    rr_ok: bool = True
    regime_ok: bool = True
    volatility_ok: bool = True
    whale_risk_ok: bool = True
    
    @property
    def is_allowed(self) -> bool:
        """Разрешена ли сделка (ALLOW или LIMIT)."""
        return self.status in (RiskDecisionStatus.ALLOW, RiskDecisionStatus.LIMIT)
    
    @property
    def is_blocked(self) -> bool:
        """Заблокирована ли сделка."""
        return self.status == RiskDecisionStatus.BLOCK
    
    @property
    def is_limited(self) -> bool:
        """Есть ли ограничения."""
        return self.status == RiskDecisionStatus.LIMIT
    
    def get_reasons_text(self) -> list[str]:
        """Получить причины для UX."""
        return self.reasons
    
    def to_dict(self) -> dict:
        """Преобразовать в словарь."""
        return {
            "status": self.status.value,
            "reasons": self.reasons,
            "limits": [lim.value for lim in self.limits],
            "confidence_ok": self.confidence_ok,
            "rr_ok": self.rr_ok,
            "regime_ok": self.regime_ok,
            "volatility_ok": self.volatility_ok,
            "whale_risk_ok": self.whale_risk_ok,
        }
    
    @classmethod
    def allow(cls) -> "RiskDecision":
        """Создать решение ALLOW."""
        return cls(status=RiskDecisionStatus.ALLOW)
    
    @classmethod
    def limit(
        cls,
        limits: list[RiskLimit],
        reasons: list[str] | None = None,
    ) -> "RiskDecision":
        """Создать решение LIMIT."""
        return cls(
            status=RiskDecisionStatus.LIMIT,
            limits=limits,
            reasons=reasons or [],
        )
    
    @classmethod
    def block(
        cls,
        reasons: list[str],
        confidence_ok: bool = True,
        rr_ok: bool = True,
        regime_ok: bool = True,
        volatility_ok: bool = True,
        whale_risk_ok: bool = True,
    ) -> "RiskDecision":
        """Создать решение BLOCK."""
        return cls(
            status=RiskDecisionStatus.BLOCK,
            reasons=reasons,
            confidence_ok=confidence_ok,
            rr_ok=rr_ok,
            regime_ok=regime_ok,
            volatility_ok=volatility_ok,
            whale_risk_ok=whale_risk_ok,
        )

