"""
Prometheus метрики для мониторинга.

Метрики:
- Сигналы (count, confidence, outcomes, quality)
- Модель (accuracy, precision, recall, inference time)
- Данные (quality score, gaps, latency)
- Система (users, scans, errors)
- Алёрты (win rate drop, data quality issues, error spikes)
"""
from __future__ import annotations

import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from src.config import get_logger
from src.common.types import JsonObject

logger = get_logger(__name__)

# Опциональная зависимость
try:
    from prometheus_client import (
        REGISTRY,
        Counter,
        Gauge,
        Histogram,
        Summary,
        generate_latest,
        start_http_server,
    )
    PROMETHEUS_AVAILABLE = True
except ImportError:
    PROMETHEUS_AVAILABLE = False
    logger.warning("prometheus_client not installed. Metrics disabled.")


@dataclass
class SignalMetrics:
    """Метрики сигнала."""

    direction: str
    exchange: str
    timeframe: str
    confidence: float


@dataclass
class ModelMetrics:
    """Метрики модели."""

    accuracy: float
    precision_buy: float
    recall_buy: float
    f1_buy: float
    precision_sell: float
    recall_sell: float
    f1_sell: float


@dataclass
class AlertConfig:
    """Конфигурация алёртов."""

    # Win rate алёрты
    min_win_rate: float = 0.45          # Алёрт если WR ниже этого
    win_rate_window_hours: int = 24     # Окно для расчёта WR

    # Data quality алёрты
    min_data_quality_score: float = 0.6 # Алёрт если качество ниже
    max_data_gap_pct: float = 5.0       # Алёрт если пропусков больше %

    # Error алёрты
    max_errors_per_hour: int = 50       # Алёрт если ошибок больше
    max_consecutive_errors: int = 5     # Алёрт при последовательных ошибках

    # Signal алёрты
    min_signals_per_day: int = 1        # Алёрт если сигналов меньше
    max_rejection_rate: float = 0.95    # Алёрт если отфильтровано более %


@dataclass
class Alert:
    """Алёрт для отправки."""

    level: str  # "warning", "critical"
    component: str
    message: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
    context: JsonObject = field(default_factory=dict)

    def to_dict(self) -> JsonObject:
        return {
            "level": self.level,
            "component": self.component,
            "message": self.message,
            "timestamp": self.timestamp.isoformat(),
            "context": self.context,
        }


class AlertManager:
    """
    Менеджер алёртов.
    
    Отслеживает метрики и генерирует алёрты при превышении порогов.
    """

    def __init__(
        self,
        config: AlertConfig | None = None,
        alert_callback: Callable[[Alert], None] | None = None,
    ) -> None:
        self.config = config or AlertConfig()
        self._alert_callback = alert_callback

        # Tracking state
        self._recent_outcomes: list[tuple[datetime, str]] = []  # (timestamp, "tp"|"sl")
        self._recent_errors: list[datetime] = []
        self._consecutive_errors = 0
        self._last_signal_time: datetime | None = None
        self._signals_today = 0
        self._filtered_today = 0

        # Active alerts (to avoid duplicates)
        self._active_alerts: set[str] = set()

    def set_alert_callback(self, callback: Callable[[Alert], None]) -> None:
        """Установить callback для отправки алёртов."""
        self._alert_callback = callback

    def record_outcome(self, outcome: str) -> None:
        """Записать исход сигнала для мониторинга WR."""
        now = datetime.now(UTC)
        self._recent_outcomes.append((now, outcome))

        # Очищаем старые записи
        cutoff = now - timedelta(hours=self.config.win_rate_window_hours)
        self._recent_outcomes = [(t, o) for t, o in self._recent_outcomes if t > cutoff]

        # Проверяем WR
        self._check_win_rate()

    def record_signal(self) -> None:
        """Записать генерацию сигнала."""
        now = datetime.now(UTC)
        self._last_signal_time = now

        # Обновляем счётчик за сегодня
        today = now.date()
        if hasattr(self, '_last_signal_date') and self._last_signal_date != today:
            self._signals_today = 0
            self._filtered_today = 0
        self._last_signal_date = today
        self._signals_today += 1

        # Сбрасываем алёрт "no signals"
        self._active_alerts.discard("no_signals")

    def record_filtered(self) -> None:
        """Записать отфильтрованный сигнал."""
        self._filtered_today += 1

        # Проверяем rejection rate
        total = self._signals_today + self._filtered_today
        if total >= 10:  # Минимум 10 для статистики
            rejection_rate = self._filtered_today / total
            if rejection_rate > self.config.max_rejection_rate:
                self._fire_alert(
                    level="warning",
                    component="signal_generator",
                    message=f"High rejection rate: {rejection_rate:.1%} (>{self.config.max_rejection_rate:.0%})",
                    context={"rejection_rate": rejection_rate, "total": total},
                    alert_key="high_rejection_rate",
                )

    def record_error(self, component: str, error_type: str) -> None:
        """Записать ошибку."""
        now = datetime.now(UTC)
        self._recent_errors.append(now)
        self._consecutive_errors += 1

        # Очищаем старые ошибки (за последний час)
        cutoff = now - timedelta(hours=1)
        self._recent_errors = [t for t in self._recent_errors if t > cutoff]

        # Проверяем количество ошибок
        if len(self._recent_errors) > self.config.max_errors_per_hour:
            self._fire_alert(
                level="critical",
                component=component,
                message=f"Error spike: {len(self._recent_errors)} errors in last hour",
                context={"error_type": error_type, "count": len(self._recent_errors)},
                alert_key="error_spike",
            )

        # Проверяем последовательные ошибки
        if self._consecutive_errors >= self.config.max_consecutive_errors:
            self._fire_alert(
                level="critical",
                component=component,
                message=f"{self._consecutive_errors} consecutive errors",
                context={"error_type": error_type},
                alert_key="consecutive_errors",
            )

    def record_success(self) -> None:
        """Записать успешную операцию (сбрасывает consecutive errors)."""
        self._consecutive_errors = 0

    def record_data_quality(
        self,
        symbol: str,
        exchange: str,
        quality_score: float,
        missing_pct: float,
    ) -> None:
        """Записать качество данных."""
        if quality_score < self.config.min_data_quality_score:
            self._fire_alert(
                level="warning",
                component="data_collector",
                message=f"Low data quality for {symbol} ({exchange}): {quality_score:.2f}",
                context={
                    "symbol": symbol,
                    "exchange": exchange,
                    "quality_score": quality_score,
                    "missing_pct": missing_pct,
                },
                alert_key=f"data_quality_{symbol}_{exchange}",
            )

        if missing_pct > self.config.max_data_gap_pct:
            self._fire_alert(
                level="warning",
                component="data_collector",
                message=f"Data gaps for {symbol} ({exchange}): {missing_pct:.1f}%",
                context={"symbol": symbol, "exchange": exchange, "missing_pct": missing_pct},
                alert_key=f"data_gaps_{symbol}_{exchange}",
            )

    def check_signal_generation(self) -> None:
        """Проверить, генерируются ли сигналы."""
        if self._last_signal_time is None:
            return

        hours_since_signal = (datetime.now(UTC) - self._last_signal_time).total_seconds() / 3600

        if hours_since_signal > 24 and self._signals_today < self.config.min_signals_per_day:
            self._fire_alert(
                level="warning",
                component="signal_generator",
                message=f"No signals in {hours_since_signal:.1f} hours",
                context={"hours": hours_since_signal, "signals_today": self._signals_today},
                alert_key="no_signals",
            )

    def _check_win_rate(self) -> None:
        """Проверить win rate."""
        if len(self._recent_outcomes) < 10:  # Минимум 10 для статистики
            return

        wins = sum(1 for _, o in self._recent_outcomes if o == "tp")
        total = len(self._recent_outcomes)
        win_rate = wins / total

        if win_rate < self.config.min_win_rate:
            self._fire_alert(
                level="warning",
                component="model",
                message=f"Low win rate: {win_rate:.1%} (min: {self.config.min_win_rate:.0%})",
                context={"win_rate": win_rate, "sample_size": total},
                alert_key="low_win_rate",
            )
        else:
            # Сбрасываем алёрт если WR восстановился
            self._active_alerts.discard("low_win_rate")

    def _fire_alert(
        self,
        level: str,
        component: str,
        message: str,
        context: JsonObject,
        alert_key: str,
    ) -> None:
        """Сгенерировать алёрт."""
        # Избегаем дубликатов
        if alert_key in self._active_alerts:
            return

        self._active_alerts.add(alert_key)

        alert = Alert(
            level=level,
            component=component,
            message=message,
            context=context,
        )

        logger.warning(f"ALERT [{level.upper()}] {component}: {message}")

        if self._alert_callback:
            try:
                self._alert_callback(alert)
            except Exception as e:
                logger.error(f"Failed to send alert: {e}")

    def clear_alert(self, alert_key: str) -> None:
        """Сбросить алёрт."""
        self._active_alerts.discard(alert_key)

    def get_active_alerts(self) -> list[str]:
        """Получить список активных алёртов."""
        return list(self._active_alerts)


class MetricsCollector:
    """
    Коллектор Prometheus метрик.
    
    Экспортирует метрики через HTTP endpoint для Prometheus.
    """

    _instance: MetricsCollector | None = None

    def __new__(cls, *args, **kwargs):
        """Singleton pattern."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, port: int = 8000) -> None:
        if hasattr(self, '_initialized'):
            return

        self.port = port
        self._initialized = True
        self._server_started = False

        if not PROMETHEUS_AVAILABLE:
            return

        # === Сигналы ===
        self.signals_generated = Counter(
            'crypto_bot_signals_generated_total',
            'Total number of signals generated',
            ['direction', 'exchange', 'timeframe'],
        )

        self.signal_confidence = Histogram(
            'crypto_bot_signal_confidence',
            'Distribution of signal confidence scores',
            buckets=[0.5, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95],
        )

        self.signal_outcomes = Counter(
            'crypto_bot_signal_outcomes_total',
            'Signal outcomes (tp/sl/timeout)',
            ['outcome', 'direction'],
        )

        # === Модель ===
        self.model_accuracy = Gauge(
            'crypto_bot_model_accuracy',
            'Current model accuracy',
        )

        self.model_precision = Gauge(
            'crypto_bot_model_precision',
            'Model precision',
            ['class'],
        )

        self.model_recall = Gauge(
            'crypto_bot_model_recall',
            'Model recall',
            ['class'],
        )

        self.model_f1 = Gauge(
            'crypto_bot_model_f1',
            'Model F1 score',
            ['class'],
        )

        self.model_inference_duration = Histogram(
            'crypto_bot_model_inference_seconds',
            'Time for model inference',
            buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0],
        )

        # === Сканирование ===
        self.scans_total = Counter(
            'crypto_bot_scans_total',
            'Total number of market scans',
            ['exchange', 'timeframe'],
        )

        self.scan_duration = Histogram(
            'crypto_bot_scan_duration_seconds',
            'Time to complete a market scan',
            ['exchange'],
            buckets=[1, 5, 10, 30, 60, 120],
        )

        self.symbols_scanned = Counter(
            'crypto_bot_symbols_scanned_total',
            'Total symbols scanned',
            ['exchange'],
        )

        # === Пользователи ===
        self.active_users = Gauge(
            'crypto_bot_active_users',
            'Number of active users',
        )

        self.user_actions = Counter(
            'crypto_bot_user_actions_total',
            'User actions',
            ['action'],  # start, scan, settings, etc.
        )

        # === Данные ===
        self.data_fetch_duration = Histogram(
            'crypto_bot_data_fetch_seconds',
            'Time to fetch market data',
            ['exchange', 'endpoint'],
            buckets=[0.1, 0.5, 1.0, 2.5, 5.0, 10.0],
        )

        self.data_fetch_errors = Counter(
            'crypto_bot_data_fetch_errors_total',
            'Data fetch errors',
            ['exchange', 'error_type'],
        )

        # === Система ===
        self.errors_total = Counter(
            'crypto_bot_errors_total',
            'Total errors',
            ['component'],
        )

        self.retrain_total = Counter(
            'crypto_bot_retrain_total',
            'Model retrain count',
        )

        self.retrain_duration = Histogram(
            'crypto_bot_retrain_duration_seconds',
            'Model retrain duration',
            buckets=[60, 300, 600, 1800, 3600],
        )

        # === Качество сигналов ===
        self.signal_win_rate = Gauge(
            'crypto_bot_signal_win_rate',
            'Rolling win rate of signals',
            ['timeframe'],
        )

        self.signal_rejection_rate = Gauge(
            'crypto_bot_signal_rejection_rate',
            'Rate of filtered/rejected signals',
        )

        self.signal_confidence_mean = Gauge(
            'crypto_bot_signal_confidence_mean',
            'Mean confidence of generated signals',
        )

        # === Качество данных ===
        self.data_quality_score = Gauge(
            'crypto_bot_data_quality_score',
            'Data quality score (0-1)',
            ['exchange', 'symbol'],
        )

        self.data_gap_pct = Gauge(
            'crypto_bot_data_gap_pct',
            'Percentage of missing candles',
            ['exchange', 'symbol'],
        )

        self.data_latency = Histogram(
            'crypto_bot_data_latency_seconds',
            'Data latency (time since last candle)',
            ['exchange'],
            buckets=[1, 5, 10, 30, 60, 120, 300],
        )

        # === Калибровка ===
        self.calibration_count = Gauge(
            'crypto_bot_calibration_count',
            'Number of threshold calibrations performed',
        )

        self.threshold_value = Gauge(
            'crypto_bot_threshold_value',
            'Current confidence threshold',
            ['symbol_group'],
        )

        # === Алёрты ===
        self.alerts_total = Counter(
            'crypto_bot_alerts_total',
            'Total alerts fired',
            ['level', 'component'],
        )

        self.active_alerts = Gauge(
            'crypto_bot_active_alerts',
            'Number of active alerts',
        )

        # === Scheduler ===
        self.scheduler_task_errors_total = Counter(
            'crypto_bot_scheduler_task_errors_total',
            'Total number of task execution errors',
            ['task_name'],
        )

        self.scheduler_task_duration_seconds = Histogram(
            'crypto_bot_scheduler_task_duration_seconds',
            'Task execution duration in seconds',
            ['task_name'],
            buckets=[0.1, 0.5, 1.0, 5.0, 10.0, 30.0, 60.0, 300.0, 600.0],
        )

        self.scheduler_task_running = Gauge(
            'crypto_bot_scheduler_task_running',
            'Number of currently running tasks',
            ['task_name'],
        )

        self.scheduler_task_runs_total = Counter(
            'crypto_bot_scheduler_task_runs_total',
            'Total number of task runs',
            ['task_name', 'status'],  # status: success, error, timeout
        )

        # === ML Worker (ERROR-58/59/63) ===
        self.ml_worker_status = Gauge(
            'crypto_bot_ml_worker_status',
            'ML Worker status (1=running, 0.5=degraded, 0=stopped)',
        )

        self.ml_worker_inference_duration = Histogram(
            'crypto_bot_ml_worker_inference_seconds',
            'ML Worker inference duration',
            buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0],
        )

        self.ml_worker_requests_total = Counter(
            'crypto_bot_ml_worker_requests_total',
            'Total ML Worker inference requests',
            ['status'],  # success, error, timeout, validation_failed
        )

        self.ml_worker_restarts_total = Counter(
            'crypto_bot_ml_worker_restarts_total',
            'Total ML Worker restarts',
        )

        self.ml_worker_consecutive_errors = Gauge(
            'crypto_bot_ml_worker_consecutive_errors',
            'Number of consecutive ML Worker errors',
        )

        self.ml_worker_error_rate = Gauge(
            'crypto_bot_ml_worker_error_rate',
            'ML Worker error rate (0-1)',
        )

        self.ml_worker_avg_inference_ms = Gauge(
            'crypto_bot_ml_worker_avg_inference_ms',
            'Average ML Worker inference time in milliseconds',
        )

        self.ml_confidence_distribution = Histogram(
            'crypto_bot_ml_confidence_distribution',
            'Distribution of ML confidence scores',
            ['direction'],  # BUY, SELL
            buckets=[0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 1.0],
        )

        logger.info("Prometheus metrics initialized")

    def start_server(self) -> None:
        """Запустить HTTP сервер для Prometheus."""
        if not PROMETHEUS_AVAILABLE:
            logger.warning("Cannot start metrics server: prometheus_client not available")
            return

        if self._server_started:
            return

        try:
            start_http_server(self.port)
            self._server_started = True
            logger.info(f"Prometheus metrics available at http://localhost:{self.port}/metrics")
        except Exception as e:
            logger.error(f"Failed to start metrics server: {e}")

    def record_signal(
        self,
        direction: str,
        exchange: str,
        timeframe: str,
        confidence: float,
    ) -> None:
        """Записать метрики сигнала."""
        if not PROMETHEUS_AVAILABLE:
            return

        self.signals_generated.labels(
            direction=direction,
            exchange=exchange,
            timeframe=timeframe,
        ).inc()

        self.signal_confidence.observe(confidence)

    def record_outcome(
        self,
        outcome: str,
        direction: str,
    ) -> None:
        """Записать исход сигнала."""
        if not PROMETHEUS_AVAILABLE:
            return

        self.signal_outcomes.labels(
            outcome=outcome,
            direction=direction,
        ).inc()

    def record_scan(
        self,
        exchange: str,
        timeframe: str,
        duration: float,
        symbols_count: int,
    ) -> None:
        """Записать метрики сканирования."""
        if not PROMETHEUS_AVAILABLE:
            return

        self.scans_total.labels(
            exchange=exchange,
            timeframe=timeframe,
        ).inc()

        self.scan_duration.labels(exchange=exchange).observe(duration)

        self.symbols_scanned.labels(exchange=exchange).inc(symbols_count)

    def update_model_metrics(self, metrics: ModelMetrics) -> None:
        """Обновить метрики модели."""
        if not PROMETHEUS_AVAILABLE:
            return

        self.model_accuracy.set(metrics.accuracy)

        self.model_precision.labels(class_='buy').set(metrics.precision_buy)
        self.model_recall.labels(class_='buy').set(metrics.recall_buy)
        self.model_f1.labels(class_='buy').set(metrics.f1_buy)

        self.model_precision.labels(class_='sell').set(metrics.precision_sell)
        self.model_recall.labels(class_='sell').set(metrics.recall_sell)
        self.model_f1.labels(class_='sell').set(metrics.f1_sell)

    def record_inference(self, duration: float) -> None:
        """Записать время inference."""
        if not PROMETHEUS_AVAILABLE:
            return

        self.model_inference_duration.observe(duration)

    def record_data_fetch(
        self,
        exchange: str,
        endpoint: str,
        duration: float,
        error: str | None = None,
    ) -> None:
        """Записать метрики загрузки данных."""
        if not PROMETHEUS_AVAILABLE:
            return

        self.data_fetch_duration.labels(
            exchange=exchange,
            endpoint=endpoint,
        ).observe(duration)

        if error:
            self.data_fetch_errors.labels(
                exchange=exchange,
                error_type=error,
            ).inc()

    def set_active_users(self, count: int) -> None:
        """Установить количество активных пользователей."""
        if not PROMETHEUS_AVAILABLE:
            return

        self.active_users.set(count)

    def record_user_action(self, action: str) -> None:
        """Записать действие пользователя."""
        if not PROMETHEUS_AVAILABLE:
            return

        self.user_actions.labels(action=action).inc()

    def record_error(self, component: str) -> None:
        """Записать ошибку."""
        if not PROMETHEUS_AVAILABLE:
            return

        self.errors_total.labels(component=component).inc()

    def record_retrain(self, duration: float) -> None:
        """Записать retrain."""
        if not PROMETHEUS_AVAILABLE:
            return

        self.retrain_total.inc()
        self.retrain_duration.observe(duration)

    def update_win_rate(self, timeframe: str, win_rate: float) -> None:
        """Обновить win rate для таймфрейма."""
        if not PROMETHEUS_AVAILABLE:
            return

        self.signal_win_rate.labels(timeframe=timeframe).set(win_rate)

    def update_rejection_rate(self, rejection_rate: float) -> None:
        """Обновить rejection rate."""
        if not PROMETHEUS_AVAILABLE:
            return

        self.signal_rejection_rate.set(rejection_rate)

    def update_confidence_mean(self, mean_confidence: float) -> None:
        """Обновить среднюю confidence."""
        if not PROMETHEUS_AVAILABLE:
            return

        self.signal_confidence_mean.set(mean_confidence)

    def record_data_quality(
        self,
        exchange: str,
        symbol: str,
        quality_score: float,
        gap_pct: float,
    ) -> None:
        """Записать качество данных."""
        if not PROMETHEUS_AVAILABLE:
            return

        self.data_quality_score.labels(exchange=exchange, symbol=symbol).set(quality_score)
        self.data_gap_pct.labels(exchange=exchange, symbol=symbol).set(gap_pct)

    def record_data_latency(self, exchange: str, latency_seconds: float) -> None:
        """Записать latency данных."""
        if not PROMETHEUS_AVAILABLE:
            return

        self.data_latency.labels(exchange=exchange).observe(latency_seconds)

    def update_calibration_metrics(
        self,
        calibration_count: int,
        thresholds: dict[str, float],
    ) -> None:
        """Обновить метрики калибровки."""
        if not PROMETHEUS_AVAILABLE:
            return

        self.calibration_count.set(calibration_count)
        for group, value in thresholds.items():
            self.threshold_value.labels(symbol_group=group).set(value)

    def record_alert(self, level: str, component: str) -> None:
        """Записать алёрт."""
        if not PROMETHEUS_AVAILABLE:
            return

        self.alerts_total.labels(level=level, component=component).inc()

    def update_active_alerts(self, count: int) -> None:
        """Обновить количество активных алёртов."""
        if not PROMETHEUS_AVAILABLE:
            return

        self.active_alerts.set(count)

    def record_scheduler_task_error(self, task_name: str) -> None:
        """Записать ошибку выполнения задачи."""
        if not PROMETHEUS_AVAILABLE:
            return

        self.scheduler_task_errors_total.labels(task_name=task_name).inc()
        self.scheduler_task_runs_total.labels(task_name=task_name, status="error").inc()

    def record_scheduler_task_duration(self, task_name: str, duration_seconds: float) -> None:
        """Записать длительность выполнения задачи."""
        if not PROMETHEUS_AVAILABLE:
            return

        self.scheduler_task_duration_seconds.labels(task_name=task_name).observe(duration_seconds)

    def update_scheduler_task_running(self, task_name: str, count: int) -> None:
        """Обновить количество выполняющихся задач."""
        if not PROMETHEUS_AVAILABLE:
            return

        self.scheduler_task_running.labels(task_name=task_name).set(count)

    def record_scheduler_task_run(self, task_name: str, status: str) -> None:
        """
        Записать выполнение задачи.
        
        Args:
            task_name: имя задачи
            status: статус выполнения (success, error, timeout)
        """
        if not PROMETHEUS_AVAILABLE:
            return

        self.scheduler_task_runs_total.labels(task_name=task_name, status=status).inc()

    # === ML Worker Metrics (ERROR-63) ===

    def update_ml_worker_status(
        self,
        running: bool,
        degraded: bool,
    ) -> None:
        """
        Update ML Worker status.
        
        Args:
            running: Whether worker is running
            degraded: Whether worker is in degraded mode
        """
        if not PROMETHEUS_AVAILABLE:
            return

        if not running:
            status = 0.0
        elif degraded:
            status = 0.5
        else:
            status = 1.0

        self.ml_worker_status.set(status)

    def record_ml_worker_inference(
        self,
        duration_seconds: float,
        success: bool,
        timeout: bool = False,
        validation_failed: bool = False,
        direction: str | None = None,
        confidence: float | None = None,
    ) -> None:
        """
        Record ML Worker inference metrics.
        
        Args:
            duration_seconds: Inference duration
            success: Whether inference was successful
            timeout: Whether inference timed out
            validation_failed: Whether input validation failed
            direction: Prediction direction (BUY/SELL)
            confidence: Prediction confidence
        """
        if not PROMETHEUS_AVAILABLE:
            return

        # Record duration
        self.ml_worker_inference_duration.observe(duration_seconds)

        # Record status
        if validation_failed:
            status = "validation_failed"
        elif timeout:
            status = "timeout"
        elif success:
            status = "success"
        else:
            status = "error"
        self.ml_worker_requests_total.labels(status=status).inc()

        # Record confidence distribution for successful predictions
        if success and direction and confidence:
            self.ml_confidence_distribution.labels(direction=direction).observe(confidence)

    def record_ml_worker_restart(self) -> None:
        """Record ML Worker restart."""
        if not PROMETHEUS_AVAILABLE:
            return

        self.ml_worker_restarts_total.inc()

    def update_ml_worker_stats(
        self,
        consecutive_errors: int,
        error_rate: float,
        avg_inference_ms: float,
    ) -> None:
        """
        Update ML Worker aggregated stats.
        
        Args:
            consecutive_errors: Number of consecutive errors
            error_rate: Error rate (0-1)
            avg_inference_ms: Average inference time in milliseconds
        """
        if not PROMETHEUS_AVAILABLE:
            return

        self.ml_worker_consecutive_errors.set(consecutive_errors)
        self.ml_worker_error_rate.set(error_rate)
        self.ml_worker_avg_inference_ms.set(avg_inference_ms)

    @contextmanager
    def measure_time(self, metric_name: str) -> Generator[None, None, None]:
        """Context manager для измерения времени."""
        start = time.time()
        try:
            yield
        finally:
            duration = time.time() - start
            if metric_name == "inference":
                self.record_inference(duration)


# Singleton instance
_collector: MetricsCollector | None = None


def get_metrics_collector(port: int = 8000) -> MetricsCollector:
    """Получить singleton MetricsCollector."""
    global _collector
    if _collector is None:
        _collector = MetricsCollector(port=port)
    return _collector


# Удобные функции
def record_signal(
    direction: str,
    exchange: str,
    timeframe: str,
    confidence: float,
) -> None:
    """Записать сигнал."""
    get_metrics_collector().record_signal(direction, exchange, timeframe, confidence)


def record_signal_outcome(outcome: str, direction: str) -> None:
    """Записать исход сигнала."""
    get_metrics_collector().record_outcome(outcome, direction)


def record_scan_duration(
    exchange: str,
    timeframe: str,
    duration: float,
    symbols_count: int,
) -> None:
    """Записать время сканирования."""
    get_metrics_collector().record_scan(exchange, timeframe, duration, symbols_count)


def record_model_inference(duration: float) -> None:
    """Записать время inference."""
    get_metrics_collector().record_inference(duration)


def update_model_metrics(metrics: ModelMetrics) -> None:
    """Обновить метрики модели."""
    get_metrics_collector().update_model_metrics(metrics)


def record_data_quality(
    exchange: str,
    symbol: str,
    quality_score: float,
    gap_pct: float,
) -> None:
    """Записать качество данных."""
    get_metrics_collector().record_data_quality(exchange, symbol, quality_score, gap_pct)


def record_alert(level: str, component: str) -> None:
    """Записать алёрт."""
    get_metrics_collector().record_alert(level, component)


def update_calibration_metrics(
    calibration_count: int,
    thresholds: dict[str, float],
) -> None:
    """Обновить метрики калибровки."""
    get_metrics_collector().update_calibration_metrics(calibration_count, thresholds)


# Alert manager singleton
_alert_manager: AlertManager | None = None


def get_alert_manager(config: AlertConfig | None = None) -> AlertManager:
    """Получить singleton AlertManager."""
    global _alert_manager
    if _alert_manager is None:
        _alert_manager = AlertManager(config=config)
    return _alert_manager

