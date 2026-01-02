"""
Сервис сканирования для Telegram.

Тонкий shim-модуль, делегирующий вызовы в app/services/manual_scan.
Сохранён для обратной совместимости импортов.
"""
from __future__ import annotations

# Re-export из app/services для обратной совместимости
from src.app.services.manual_scan import (
    ManualScanService,
    ScanResult,
    ScanResultReason,
    ScanSummary,
    TFStats,
    get_model,
    scan_market,
)

__all__ = [
    "ManualScanService",
    "ScanResult",
    "ScanResultReason",
    "ScanSummary",
    "TFStats",
    "get_model",
    "scan_market",
]


# Обратная совместимость: scan_market_simple
async def scan_market_simple(
    exchange,
    market_type,
    mode,
    timeframes: list[str],
    top_n: int,
    confidence_threshold: float,
    min_rr: float,
    regime_filter_enabled: bool,
):
    """Упрощённая версия без callback (для совместимости)."""
    return await scan_market(
        exchange=exchange,
        market_type=market_type,
        mode=mode,
        timeframes=timeframes,
        top_n=top_n,
        confidence_threshold=confidence_threshold,
        min_rr=min_rr,
        regime_filter_enabled=regime_filter_enabled,
        progress_callback=None,
    )
