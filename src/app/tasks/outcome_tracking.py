"""
Outcome tracking task.

Checks signal outcomes and updates their status for model calibration.
"""
from __future__ import annotations

from src.config import get_logger
from src.common.logging import bind_request_id

logger = get_logger(__name__)


async def check_signal_outcomes_task(max_signals: int = 50) -> None:
    """
    Задача для проверки исходов сигналов (outcome tracking).
    
    Проверяет сигналы без outcome спустя horizon времени и обновляет их.
    Используется для калибровки модели и адаптации порогов.
    
    Args:
        max_signals: Maximum number of signals to check per run
    """
    with bind_request_id("task:outcome_tracking"):
        from src.signals.outcome_tracker import OutcomeTracker

        try:
            tracker = OutcomeTracker()
            stats = await tracker.check_pending_signals(max_signals=max_signals)

            if stats["checked"] > 0:
                logger.info(
                    f"Outcome tracking: checked={stats['checked']}, "
                    f"tp={stats['tp']}, sl={stats['sl']}, expired={stats['expired']}, "
                    f"errors={stats['errors']}"
                )
        except Exception as e:
            logger.error(f"Outcome tracking task failed: {e}", exc_info=True)

