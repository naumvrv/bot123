"""
Scheduled tasks module.

Contains all periodic/scheduled tasks that were previously embedded in scheduler.
This separation follows the Single Responsibility Principle.
"""
from __future__ import annotations

from src.app.tasks.ml_health_check import make_ml_health_check_task, ml_quality_check_task
from src.app.tasks.outcome_tracking import check_signal_outcomes_task
from src.app.tasks.threshold_calibration import make_calibrate_thresholds_task
from src.app.tasks.watchlist_scan import watchlist_scan_task

__all__ = [
    "check_signal_outcomes_task",
    "make_calibrate_thresholds_task",
    "watchlist_scan_task",
    "make_ml_health_check_task",
    "ml_quality_check_task",
]
