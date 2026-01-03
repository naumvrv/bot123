"""
Risk Engine — главный защитник капитала.

Отвечает на вопрос: МОЖЕМ ЛИ МЫ СЕБЕ ПОЗВОЛИТЬ ЭТУ СДЕЛКУ?

Возвращает:
- ALLOW — сценарий разрешён
- LIMIT — разрешено с ограничениями (только спот / малый объём)
- BLOCK — сценарий отменён

Risk Engine может отменить ВСЁ.
"""
from src.level_up.risk_engine.contracts import (
    RiskDecision,
    RiskDecisionStatus,
    RiskLimit,
)
from src.level_up.risk_engine.engine import RiskEngine, RiskEngineConfig

__all__ = [
    "RiskDecision",
    "RiskDecisionStatus",
    "RiskEngine",
    "RiskEngineConfig",
    "RiskLimit",
]

