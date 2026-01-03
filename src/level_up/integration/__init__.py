"""
Integration модуль — адаптеры для подключения level_up к существующему коду.

Позволяет постепенно мигрировать на новую архитектуру без ломания текущего функционала.

Компоненты:
- ScanPipelineAdapter: адаптер для manual_scan и watchlist_scan
- DecisionFlowService: сервис для использования полного decision-flow
"""
from src.level_up.integration.scan_adapter import (
    ScanPipelineAdapter,
    ScanWithDecisionFlowResult,
)

__all__ = [
    "ScanPipelineAdapter",
    "ScanWithDecisionFlowResult",
]

