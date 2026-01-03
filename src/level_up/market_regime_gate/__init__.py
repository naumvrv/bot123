"""
Market Regime Gate — жёсткий фильтр.

Если allowed=false → ничего дальше не вызывается.
Это первый уровень защиты капитала.
"""
from src.level_up.market_regime_gate.contracts import (
    MarketRegimeDecision,
    RegimeBlockReason,
)
from src.level_up.market_regime_gate.gate import MarketRegimeGate
from src.level_up.market_regime_gate.transition_filter import (
    TransitionFilter,
    TransitionFilterConfig,
    TransitionFilterResult,
)

__all__ = [
    "MarketRegimeDecision",
    "MarketRegimeGate",
    "RegimeBlockReason",
    "TransitionFilter",
    "TransitionFilterConfig",
    "TransitionFilterResult",
]

