"""
Online Learning для инкрементального обновления модели.

Модель адаптируется к изменениям рынка без полного переобучения
на основе исходов реальных сделок.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import numpy as np

from src.config import SignalDirection, get_logger
from src.signals.generator import SignalCandidate

logger = get_logger(__name__)


@dataclass
class FeedbackSample:
    """Сэмпл с обратной связью от реальной сделки."""

    features: np.ndarray  # фичи на момент сигнала
    predicted_direction: SignalDirection
    predicted_confidence: float
    actual_outcome: str  # "tp", "sl", "timeout", "open"
    pnl: float | None  # P&L если сделка закрыта
    timestamp: datetime = field(default_factory=datetime.utcnow)

    def get_label(self) -> int:
        """
        Получить лейбл на основе исхода.
        
        0 = HOLD (неправильное предсказание или timeout)
        1 = BUY (правильный BUY)
        2 = SELL (правильный SELL)
        """
        if self.actual_outcome == "open":
            return 0  # Ещё не знаем

        if self.actual_outcome == "tp":
            # Take profit достигнут - предсказание верное
            if self.predicted_direction == SignalDirection.BUY:
                return 1
            elif self.predicted_direction == SignalDirection.SELL:
                return 2
            return 0

        elif self.actual_outcome == "sl":
            # Stop loss - предсказание неверное
            return 0

        else:  # timeout
            return 0


class OnlineLearner:
    """
    Инкрементальное обучение модели на свежих данных.
    
    Особенности:
    - Накапливает сэмплы в буфере
    - Периодически обновляет модель
    - Использует weighted samples (свежие данные важнее)
    - Мониторит drift и performance
    """

    def __init__(
        self,
        buffer_size: int = 1000,
        update_threshold: int = 100,  # минимум сэмплов для обновления
        recency_weight: float = 0.9,  # вес давности
        min_samples_per_class: int = 10,
    ) -> None:
        self.buffer_size = buffer_size
        self.update_threshold = update_threshold
        self.recency_weight = recency_weight
        self.min_samples_per_class = min_samples_per_class

        self.buffer: deque[FeedbackSample] = deque(maxlen=buffer_size)
        self._model = None
        self._update_count = 0
        self._performance_history: list[dict] = []

    def set_model(self, model: Any) -> None:
        """Установить модель для обновления."""
        self._model = model

    async def add_feedback(
        self,
        signal: SignalCandidate,
        outcome: str,
        pnl: float | None = None,
    ) -> None:
        """
        Добавить обратную связь от сделки.
        
        Args:
            signal: исходный сигнал
            outcome: результат ("tp", "sl", "timeout", "open")
            pnl: P&L если известен
        """
        sample = FeedbackSample(
            features=signal.features_snapshot.to_array(),
            predicted_direction=signal.direction,
            predicted_confidence=signal.confidence,
            actual_outcome=outcome,
            pnl=pnl,
        )

        self.buffer.append(sample)

        logger.debug(f"Added feedback: {outcome}, buffer size: {len(self.buffer)}")

        # Проверяем, нужно ли обновить модель
        if len(self.buffer) >= self.update_threshold:
            await self._check_and_update()

    async def _check_and_update(self) -> None:
        """Проверить условия и обновить модель."""

        # Считаем сэмплы по классам
        class_counts = self._count_classes()

        if all(c >= self.min_samples_per_class for c in class_counts.values()):
            await self._incremental_update()

    def _count_classes(self) -> dict[int, int]:
        """Подсчитать сэмплы по классам."""
        counts = {0: 0, 1: 0, 2: 0}

        for sample in self.buffer:
            label = sample.get_label()
            counts[label] = counts.get(label, 0) + 1

        return counts

    async def _incremental_update(self) -> None:
        """
        Инкрементальное обновление модели.
        
        Использует partial_fit для моделей, которые это поддерживают,
        или fine-tuning для других.
        """
        if self._model is None:
            logger.warning("No model set for online learning")
            return

        # Готовим данные
        X, y, weights = self._prepare_update_data()

        if len(X) < self.update_threshold:
            return

        logger.info(f"Incremental update with {len(X)} samples")

        try:
            # Пытаемся использовать partial_fit
            if hasattr(self._model, 'partial_fit'):
                self._model.partial_fit(X, y, sample_weight=weights)
                logger.info("Partial fit completed")

            # Для ансамблей - обновляем веса
            elif hasattr(self._model, 'base_models'):
                self._update_ensemble_weights(X, y)

            # Для других - пробуем warm_start
            elif hasattr(self._model, 'warm_start'):
                old_warm_start = getattr(self._model, 'warm_start', False)
                self._model.warm_start = True
                self._model.fit(X, y, sample_weight=weights)
                self._model.warm_start = old_warm_start

            else:
                logger.warning("Model doesn't support incremental learning")
                return

            self._update_count += 1
            self._track_performance(X, y)

            # Очищаем часть буфера (оставляем последние N)
            keep_size = self.buffer_size // 2
            while len(self.buffer) > keep_size:
                self.buffer.popleft()

            logger.info(f"Online update #{self._update_count} completed")

        except Exception as e:
            logger.error(f"Online update failed: {e}")

    def _prepare_update_data(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """
        Подготовить данные для обновления.
        
        Returns:
            (X, y, weights)
        """
        X_list = []
        y_list = []
        weights_list = []

        n_samples = len(self.buffer)

        for i, sample in enumerate(self.buffer):
            if sample.actual_outcome == "open":
                continue  # Пропускаем незакрытые сделки

            X_list.append(sample.features)
            y_list.append(sample.get_label())

            # Recency weight: свежие сэмплы важнее
            recency = i / n_samples  # 0 для старых, 1 для новых
            weight = self.recency_weight ** (1 - recency)
            weights_list.append(weight)

        if not X_list:
            return np.array([]), np.array([]), np.array([])

        X = np.array(X_list)
        y = np.array(y_list)
        weights = np.array(weights_list)

        # Нормализуем веса
        weights = weights / weights.sum() * len(weights)

        return X, y, weights

    def _update_ensemble_weights(
        self,
        X: np.ndarray,
        y: np.ndarray,
    ) -> None:
        """Обновить веса ансамбля на основе performance."""
        if not hasattr(self._model, 'base_models'):
            return

        from sklearn.metrics import f1_score

        for tm in self._model.base_models:
            try:
                y_pred = tm.model.predict(X)
                f1 = f1_score(y, y_pred, average='macro', zero_division=0)

                # Обновляем вес: лучший F1 = больший вес
                tm.weight = max(0.1, f1)

            except Exception:
                continue

        # Нормализуем веса
        total_weight = sum(tm.weight for tm in self._model.base_models)
        if total_weight > 0:
            for tm in self._model.base_models:
                tm.weight /= total_weight

    def _track_performance(self, X: np.ndarray, y: np.ndarray) -> None:
        """Отслеживать performance после обновления."""
        if self._model is None:
            return

        try:
            y_pred = self._model.predict(X)

            accuracy = (y_pred == y).mean()

            self._performance_history.append({
                "update_number": self._update_count,
                "accuracy": accuracy,
                "n_samples": len(y),
                "timestamp": datetime.now(UTC).isoformat(),
            })

            # Ограничиваем историю
            if len(self._performance_history) > 100:
                self._performance_history = self._performance_history[-100:]

            logger.info(f"Post-update accuracy: {accuracy:.4f}")

        except Exception as e:
            logger.warning(f"Performance tracking failed: {e}")

    def get_performance_stats(self) -> dict[str, Any]:
        """Получить статистику performance."""
        if not self._performance_history:
            return {
                "update_count": self._update_count,
                "buffer_size": len(self.buffer),
                "avg_accuracy": None,
            }

        accuracies = [p["accuracy"] for p in self._performance_history]

        return {
            "update_count": self._update_count,
            "buffer_size": len(self.buffer),
            "avg_accuracy": np.mean(accuracies),
            "last_accuracy": accuracies[-1] if accuracies else None,
            "accuracy_trend": np.mean(accuracies[-5:]) - np.mean(accuracies[:5]) if len(accuracies) >= 5 else None,
        }

    def detect_drift(self) -> bool:
        """
        Определить drift (ухудшение модели).
        
        Returns:
            True если обнаружен drift
        """
        if len(self._performance_history) < 10:
            return False

        recent = [p["accuracy"] for p in self._performance_history[-5:]]
        older = [p["accuracy"] for p in self._performance_history[-10:-5]]

        # Drift если accuracy падает
        if np.mean(recent) < np.mean(older) * 0.9:
            logger.warning("Model drift detected!")
            return True

        return False


def create_online_learner(
    model: Any,
    buffer_size: int = 1000,
) -> OnlineLearner:
    """
    Создать OnlineLearner для модели.
    
    Args:
        model: ML модель
        buffer_size: размер буфера
    
    Returns:
        OnlineLearner
    """
    learner = OnlineLearner(buffer_size=buffer_size)
    learner.set_model(model)
    return learner





