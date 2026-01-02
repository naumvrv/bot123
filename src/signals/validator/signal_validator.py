"""
Валидатор сигналов и управление жизненным циклом.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from src.config import (
    RegimeTrend,
    SignalEventType,
    get_logger,
    get_settings,
)
from src.signals.generator import SignalCandidate

logger = get_logger(__name__)


@dataclass
class ValidationResult:
    """Результат валидации."""

    is_valid: bool
    rejection_reasons: list[str]


class SignalValidator:
    """Валидатор сигналов с пост-ML фильтрами."""

    def __init__(
        self,
        confidence_threshold: float | None = None,
        min_rr: float | None = None,
        regime_filter_enabled: bool = True,
    ) -> None:
        settings = get_settings()

        self.confidence_threshold = confidence_threshold or settings.default_confidence_threshold
        self.min_rr = min_rr or settings.default_min_rr
        self.regime_filter_enabled = regime_filter_enabled

        # Порог высокой волатильности (ATR percentile)
        self.high_vol_threshold = settings.atr_high_vol_percentile

    def validate(self, candidate: SignalCandidate) -> ValidationResult:
        """
        Валидировать кандидат на сигнал.

        Проверки (по ТЗ):
        1. Confidence >= threshold
        2. R:R >= min_rr
        3. Regime != RANGE (если включён фильтр)
        4. Volatility не слишком высокая

        Args:
            candidate: кандидат на сигнал

        Returns:
            ValidationResult
        """
        rejection_reasons = []

        # 1. Проверка confidence
        if candidate.confidence < self.confidence_threshold:
            rejection_reasons.append(
                f"❌ Недостаточная уверенность модели ({candidate.confidence:.0%} < {self.confidence_threshold:.0%})"
            )

        # 2. Проверка R:R
        if candidate.risk_reward < self.min_rr:
            rejection_reasons.append(
                f"❌ Недостаточный R:R ({candidate.risk_reward:.1f} < {self.min_rr:.1f})"
            )

        # 3. Проверка режима (не торгуем в range)
        if self.regime_filter_enabled:
            if candidate.regime.trend == RegimeTrend.RANGE:
                rejection_reasons.append("❌ Рынок во флэте (нет тренда)")

        # 4. Проверка волатильности
        if candidate.features_snapshot:
            atr_pct = candidate.features_snapshot.atr_percentile * 100
            if atr_pct > self.high_vol_threshold:
                rejection_reasons.append(
                    f"❌ Слишком высокая волатильность (ATR {atr_pct:.0f}%)"
                )

        is_valid = len(rejection_reasons) == 0

        if not is_valid:
            logger.debug(
                f"Signal rejected for {candidate.symbol} {candidate.timeframe}: "
                f"{', '.join(rejection_reasons)}"
            )

        return ValidationResult(
            is_valid=is_valid,
            rejection_reasons=rejection_reasons,
        )


class SignalLifecycleManager:
    """Управление жизненным циклом сигналов."""

    def __init__(self) -> None:
        # Кэш активных сигналов: (symbol, tf) -> last_signal
        self._active_signals: dict[tuple[str, str], SignalCandidate] = {}
        # Время последнего сигнала для дедупликации
        self._last_signal_time: dict[tuple[str, str], datetime] = {}
        # Минимальный интервал между сигналами для одного инструмента/TF
        self._dedup_interval = timedelta(minutes=5)

    def process_candidate(
        self,
        candidate: SignalCandidate,
        validator: SignalValidator,
    ) -> tuple[SignalEventType | None, SignalCandidate | None, str | None]:
        """
        Обработать кандидата на сигнал.

        Returns:
            (event_type, signal, reason):
            - NEW: новый сигнал
            - UPDATED: обновлённый сигнал
            - CANCELLED: отменённый сигнал
            - None: ничего не изменилось
        """
        key = (candidate.symbol, candidate.timeframe)

        # Валидация
        validation = validator.validate(candidate)
        # Сохраняем rejection_reasons в кандидата для отображения в UI
        candidate.rejection_reasons = validation.rejection_reasons

        # Проверяем есть ли активный сигнал
        existing = self._active_signals.get(key)

        if not validation.is_valid:
            # Если есть активный сигнал в том же направлении - отменяем
            if existing and existing.direction == candidate.direction:
                del self._active_signals[key]
                return (
                    SignalEventType.CANCELLED,
                    existing,
                    "; ".join(validation.rejection_reasons),
                )
            return None, None, None

        # Проверяем дедуп
        last_time = self._last_signal_time.get(key)
        if last_time and (candidate.timestamp - last_time) < self._dedup_interval:
            # Слишком рано для нового сигнала
            return None, None, None

        # Если нет существующего или направление изменилось
        if not existing or existing.direction != candidate.direction:
            # Новый сигнал
            self._active_signals[key] = candidate
            self._last_signal_time[key] = candidate.timestamp
            return SignalEventType.NEW, candidate, None

        # Проверяем значительное изменение параметров
        if self._is_significant_update(existing, candidate):
            self._active_signals[key] = candidate
            return SignalEventType.UPDATED, candidate, "Levels updated"

        return None, None, None

    def _is_significant_update(
        self,
        old: SignalCandidate,
        new: SignalCandidate,
    ) -> bool:
        """Проверить, достаточно ли изменились параметры для UPDATED."""
        # Проверяем изменение SL/TP на > 1%
        sl_change = abs(float(new.stop_loss - old.stop_loss) / float(old.stop_loss))
        tp_change = abs(float(new.tp3 - old.tp3) / float(old.tp3))

        return sl_change > 0.01 or tp_change > 0.01

    def get_active_signal(self, symbol: str, timeframe: str) -> SignalCandidate | None:
        """Получить активный сигнал."""
        return self._active_signals.get((symbol, timeframe))

    def cancel_signal(
        self,
        symbol: str,
        timeframe: str,
        reason: str = "Manual cancellation",
    ) -> SignalCandidate | None:
        """Отменить сигнал вручную."""
        key = (symbol, timeframe)
        if key in self._active_signals:
            signal = self._active_signals.pop(key)
            logger.info(f"Signal cancelled for {symbol} {timeframe}: {reason}")
            return signal
        return None

    def clear_old_signals(self, max_age: timedelta = timedelta(hours=24)) -> int:
        """Очистить старые сигналы."""
        now = datetime.now(UTC).replace(tzinfo=None)
        old_keys = []

        for key, signal in self._active_signals.items():
            if (now - signal.timestamp) > max_age:
                old_keys.append(key)

        for key in old_keys:
            del self._active_signals[key]

        return len(old_keys)

