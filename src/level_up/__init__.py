"""
Level Up модуль — новая архитектура decision-flow по ТЗ.

Структура:
- data_snapshot/      — единая точка входа данных
- market_regime_gate/ — жёсткий фильтр (allowed=false → стоп)
- whale_context/      — системный риск (BLOCKED до выбора источников)
- signal_models/      — обёртки над ML моделями
- risk_engine/        — ALLOW/BLOCK/LIMIT
- meta_control/       — здоровье системы (cooldown/kill-switch)
- decision_flow/      — склейка уровней
- ux/                 — рендеринг результатов для Telegram
- legal/              — юридика (дисклеймеры, acceptance-flow)
- integration/        — адаптеры для интеграции с существующим кодом

Decision Flow (иерархия):
[0] Data Snapshot
[1] Market Regime Gate
[2] Whale Context (BLOCKED)
[3] Signal Model
[4] Risk Engine
[5] Meta Control
→ Result (ALLOW / BLOCK / LIMIT / HOLD)

Использование:
    from src.level_up import ScanPipelineAdapter
    
    adapter = ScanPipelineAdapter(collector, feature_builder, async_generator)
    result = await adapter.scan_with_decision_flow(symbol, timeframe, exchange, market_type)
    
    if result.is_allowed:
        signal = result.signal
"""

# Data Snapshot
from src.level_up.data_snapshot import MarketSnapshot, MarketSnapshotBuilder

# Market Regime Gate
from src.level_up.market_regime_gate import (
    MarketRegimeDecision,
    MarketRegimeGate,
    RegimeBlockReason,
)

# Whale Context (BLOCKED - только контракты)
from src.level_up.whale_context import (
    WhaleContextDecision,
    WhaleContextSnapshot,
    WhaleRisk,
    WhaleBias,
    WHALE_CONTEXT_ENABLED,
)

# Signal Models
from src.level_up.signal_models import (
    SignalModelProtocol,
    SignalModelResult,
    TrendContinuationAdapter,
)

# Risk Engine
from src.level_up.risk_engine import (
    RiskDecision,
    RiskDecisionStatus,
    RiskEngine,
    RiskLimit,
)

# Meta Control
from src.level_up.meta_control import (
    MetaController,
    MetaStatus,
    ModelHealthStatus,
)

# Decision Flow
from src.level_up.decision_flow import (
    DecisionFlowOrchestrator,
    DecisionFlowResult,
    DecisionStatus,
)

# UX
from src.level_up.ux import DecisionFlowRenderer

# Dashboard
from src.level_up.dashboard import (
    DashboardBuilder,
    DashboardRenderer,
    DashboardSnapshot,
    DashboardStatus,
)

# Legal
from src.level_up.legal import AcceptanceFlow, Disclaimers

# Integration
from src.level_up.integration import ScanPipelineAdapter, ScanWithDecisionFlowResult

__all__ = [
    # Data Snapshot
    "MarketSnapshot",
    "MarketSnapshotBuilder",
    # Market Regime Gate
    "MarketRegimeDecision",
    "MarketRegimeGate",
    "RegimeBlockReason",
    # Whale Context
    "WhaleContextDecision",
    "WhaleContextSnapshot",
    "WhaleRisk",
    "WhaleBias",
    "WHALE_CONTEXT_ENABLED",
    # Signal Models
    "SignalModelProtocol",
    "SignalModelResult",
    "TrendContinuationAdapter",
    # Risk Engine
    "RiskDecision",
    "RiskDecisionStatus",
    "RiskEngine",
    "RiskLimit",
    # Meta Control
    "MetaController",
    "MetaStatus",
    "ModelHealthStatus",
    # Decision Flow
    "DecisionFlowOrchestrator",
    "DecisionFlowResult",
    "DecisionStatus",
    # UX
    "DecisionFlowRenderer",
    # Dashboard
    "DashboardBuilder",
    "DashboardRenderer",
    "DashboardSnapshot",
    "DashboardStatus",
    # Legal
    "AcceptanceFlow",
    "Disclaimers",
    # Integration
    "ScanPipelineAdapter",
    "ScanWithDecisionFlowResult",
]

