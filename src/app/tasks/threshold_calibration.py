"""
Threshold calibration task.

Automatically adjusts confidence thresholds based on real signal outcomes.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from src.config import get_logger
from src.common.logging import bind_request_id

if TYPE_CHECKING:
    from src.signals.calibration_service import CalibrationService

logger = get_logger(__name__)


def make_calibrate_thresholds_task(
    calibration_service: "CalibrationService",
    lookback_days: int = 7,
    min_samples: int = 10,
):
    """
    Create calibration task with explicit dependency.
    
    Args:
        calibration_service: сервис калибровки
        lookback_days: Number of days to look back for outcome data
        min_samples: Minimum samples required per context
        
    Returns:
        Async task function
    """
    async def calibrate_thresholds_task() -> None:
        """
        Задача для автоматической калибровки порогов на основе реальных результатов.
        
        Логика:
        - Если win rate высокий (>60%) → снижает порог (больше сигналов)
        - Если win rate низкий (<50%) → повышает порог (строже фильтр)
        - Адаптируется под каждый контекст (symbol_group, regime, timeframe)
        """
        with bind_request_id("task:calibration"):
            try:
                stats = await calibration_service.calibrate_thresholds(
                    lookback_days=lookback_days,
                    min_samples_per_context=min_samples,
                )

                if stats["updated"] > 0:
                    logger.info(
                        f"Threshold calibration: updated={stats['updated']}, "
                        f"insufficient_data={stats['insufficient_data']}, "
                        f"contexts={stats['contexts_analyzed']}"
                    )

                    # Логируем топ-5 изменений
                    for adj in stats["adjustments"][:5]:
                        logger.info(
                            f"  {adj['context']}: {adj['old_threshold']:.3f} → {adj['new_threshold']:.3f} "
                            f"(WR={adj['win_rate']:.1%}, n={adj['sample_size']})"
                        )
                else:
                    logger.debug("Threshold calibration: no updates (insufficient data)")

            except Exception as e:
                logger.error(f"Threshold calibration task failed: {e}", exc_info=True)

    return calibrate_thresholds_task
