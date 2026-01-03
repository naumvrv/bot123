"""
ML Worker Health Check Task.

Periodically checks ML Worker health and updates metrics.
Triggers DEGRADED state if worker is unhealthy.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from src.config import get_logger
from src.config.constants import (
    ML_CONFIDENCE_DRIFT_THRESHOLD,
    ML_CONFIDENCE_DRIFT_WINDOW_HOURS,
    ML_ERROR_RATE_ALERT_THRESHOLD,
    ML_WORKER_DEGRADED_AFTER_N_ERRORS,
)
from src.monitoring import get_metrics_collector

if TYPE_CHECKING:
    from src.ml.runtime import MLWorkerClient

logger = get_logger(__name__)


def make_ml_health_check_task(
    worker_client: "MLWorkerClient | None",
):
    """
    Create ML health check task with explicit dependency.
    
    Args:
        worker_client: ML Worker client (может быть None если не инициализирован)
        
    Returns:
        Async task function
    """
    async def ml_health_check_task() -> None:
        """
        Periodic task to check ML Worker health.

        Performs:
        - Ping the worker to verify it's responsive
        - Update Prometheus metrics with worker stats
        - Check for error rate thresholds and log alerts
        - Update ML worker status metric

        If worker is not responsive after multiple pings, it will
        trigger DEGRADED state through the worker client callbacks.
        """
        metrics = get_metrics_collector()
        client = worker_client

        if client is None:
            logger.debug("ML Worker client not initialized, skipping health check")
            metrics.update_ml_worker_status(running=False, degraded=False)
            return

        # Update status metric
        metrics.update_ml_worker_status(
            running=client.is_running,
            degraded=client.is_degraded,
        )

        if not client.is_running:
            logger.warning("ML Worker is not running")
            return

        # Ping the worker
        ping_response = await client.ping()
        if ping_response is None:
            logger.warning("ML Worker ping failed")
            return

        logger.debug(
            f"ML Worker ping OK: status={ping_response.status}, "
            f"version={ping_response.model_version}, "
            f"uptime={ping_response.uptime_seconds:.0f}s"
        )

        # Update stats from client
        stats = client.stats
        metrics.update_ml_worker_stats(
            consecutive_errors=stats.consecutive_errors,
            error_rate=stats.error_rate,
            avg_inference_ms=stats.avg_inference_time_ms,
        )

        # Check for alerts
        if stats.error_rate > ML_ERROR_RATE_ALERT_THRESHOLD:
            logger.warning(
                f"ML Worker high error rate: {stats.error_rate:.1%} "
                f"(threshold: {ML_ERROR_RATE_ALERT_THRESHOLD:.1%})"
            )
            metrics.record_alert(level="warning", component="ml_worker")

        if stats.consecutive_errors >= ML_WORKER_DEGRADED_AFTER_N_ERRORS // 2:
            logger.warning(
                f"ML Worker consecutive errors: {stats.consecutive_errors} "
                f"(degraded threshold: {ML_WORKER_DEGRADED_AFTER_N_ERRORS})"
            )

        # Log restart count if any
        if stats.restarts_count > 0:
            logger.info(
                f"ML Worker restarts: {stats.restarts_count}, "
                f"restarts/min: {stats.restarts_per_minute:.1f}"
            )

    return ml_health_check_task


async def ml_quality_check_task() -> None:
    """
    Periodic task to check ML prediction quality.

    Monitors:
    - Confidence distribution drift
    - Direction distribution (BUY/SELL balance)
    - Latency trends

    This task is less frequent than health check (e.g., hourly).
    """
    # TODO: Implement quality monitoring
    # This would require:
    # 1. Storing recent predictions in memory or DB
    # 2. Calculating rolling statistics
    # 3. Comparing with historical baselines
    # 4. Alerting on significant drift

    logger.debug("ML quality check: not yet implemented")
