"""
Confidence Calibration для точной калибровки вероятностей.

Гарантирует, что confidence 70% означает реальные 70% вероятности успеха.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression

from src.config import get_logger

logger = get_logger(__name__)


@dataclass
class CalibrationResult:
    """Результат калибровки."""

    method: str
    original_brier_score: float
    calibrated_brier_score: float
    original_ece: float  # Expected Calibration Error
    calibrated_ece: float
    reliability_curve: dict[str, list[float]]


class ConfidenceCalibrator:
    """
    Калибратор confidence scores.
    
    Использует:
    - Isotonic Regression
    - Platt Scaling (Logistic)
    - Temperature Scaling
    
    Гарантирует, что предсказанные вероятности соответствуют
    реальным частотам успеха.
    """

    def __init__(
        self,
        method: Literal["isotonic", "platt", "temperature"] = "isotonic",
    ) -> None:
        self.method = method
        self._calibrators: dict[int, Any] = {}
        self._temperature: float = 1.0
        self._is_fitted = False

    @property
    def is_fitted(self) -> bool:
        return self._is_fitted

    def fit(
        self,
        y_proba: np.ndarray,
        y_true: np.ndarray,
    ) -> CalibrationResult:
        """
        Обучить калибратор на валидационных данных.
        
        Args:
            y_proba: предсказанные вероятности (N x n_classes)
            y_true: истинные метки (N,)
        
        Returns:
            CalibrationResult с метриками
        """
        logger.info(f"Fitting calibrator with method: {self.method}")

        n_classes = y_proba.shape[1]

        # Рассчитываем метрики до калибровки
        original_brier = self._brier_score(y_proba, y_true)
        original_ece = self._expected_calibration_error(y_proba, y_true)

        if self.method == "isotonic":
            self._fit_isotonic(y_proba, y_true, n_classes)
        elif self.method == "platt":
            self._fit_platt(y_proba, y_true, n_classes)
        elif self.method == "temperature":
            self._fit_temperature(y_proba, y_true)

        self._is_fitted = True

        # Рассчитываем метрики после калибровки
        calibrated_proba = self.transform(y_proba)
        calibrated_brier = self._brier_score(calibrated_proba, y_true)
        calibrated_ece = self._expected_calibration_error(calibrated_proba, y_true)

        # Reliability curve
        reliability = self._reliability_curve(calibrated_proba, y_true)

        logger.info(f"Calibration complete. ECE: {original_ece:.4f} -> {calibrated_ece:.4f}")

        return CalibrationResult(
            method=self.method,
            original_brier_score=original_brier,
            calibrated_brier_score=calibrated_brier,
            original_ece=original_ece,
            calibrated_ece=calibrated_ece,
            reliability_curve=reliability,
        )

    def _fit_isotonic(
        self,
        y_proba: np.ndarray,
        y_true: np.ndarray,
        n_classes: int,
    ) -> None:
        """Обучить Isotonic Regression для каждого класса."""
        for class_idx in range(n_classes):
            calibrator = IsotonicRegression(
                out_of_bounds='clip',
                y_min=0.0,
                y_max=1.0,
            )

            # Бинарная задача: этот класс vs остальные
            y_binary = (y_true == class_idx).astype(int)

            calibrator.fit(y_proba[:, class_idx], y_binary)
            self._calibrators[class_idx] = calibrator

    def _fit_platt(
        self,
        y_proba: np.ndarray,
        y_true: np.ndarray,
        n_classes: int,
    ) -> None:
        """Platt Scaling (Logistic Regression)."""
        for class_idx in range(n_classes):
            calibrator = LogisticRegression(
                max_iter=1000,
                solver='lbfgs',
            )

            y_binary = (y_true == class_idx).astype(int)

            # Reshape для LogisticRegression
            X = y_proba[:, class_idx].reshape(-1, 1)

            calibrator.fit(X, y_binary)
            self._calibrators[class_idx] = calibrator

    def _fit_temperature(
        self,
        y_proba: np.ndarray,
        y_true: np.ndarray,
    ) -> None:
        """Temperature Scaling."""
        from scipy.optimize import minimize

        def nll_loss(temperature: float) -> float:
            """Negative log-likelihood."""
            scaled = self._temperature_scale(y_proba, temperature)

            # Cross-entropy loss
            eps = 1e-10
            n_samples = len(y_true)
            loss = 0.0

            for i in range(n_samples):
                loss -= np.log(scaled[i, y_true[i]] + eps)

            return loss / n_samples

        # Оптимизируем температуру
        result = minimize(
            nll_loss,
            x0=1.0,
            method='Nelder-Mead',
            options={'maxiter': 1000},
        )

        self._temperature = float(result.x[0])
        logger.info(f"Optimal temperature: {self._temperature:.4f}")

    def _temperature_scale(
        self,
        y_proba: np.ndarray,
        temperature: float,
    ) -> np.ndarray:
        """Применить temperature scaling."""
        # Преобразуем в logits
        eps = 1e-10
        logits = np.log(y_proba + eps)

        # Делим на температуру
        scaled_logits = logits / temperature

        # Softmax обратно
        exp_logits = np.exp(scaled_logits - scaled_logits.max(axis=1, keepdims=True))
        return exp_logits / exp_logits.sum(axis=1, keepdims=True)

    def transform(self, y_proba: np.ndarray) -> np.ndarray:
        """
        Применить калибровку к вероятностям.
        
        Args:
            y_proba: некалиброванные вероятности (N x n_classes)
        
        Returns:
            калиброванные вероятности
        """
        if not self._is_fitted:
            raise RuntimeError("Calibrator is not fitted")

        if self.method == "temperature":
            return self._temperature_scale(y_proba, self._temperature)

        # Isotonic или Platt
        calibrated = np.zeros_like(y_proba)

        for class_idx, calibrator in self._calibrators.items():
            if self.method == "isotonic":
                calibrated[:, class_idx] = calibrator.predict(y_proba[:, class_idx])
            elif self.method == "platt":
                X = y_proba[:, class_idx].reshape(-1, 1)
                calibrated[:, class_idx] = calibrator.predict_proba(X)[:, 1]

        # Нормализуем чтобы сумма = 1
        row_sums = calibrated.sum(axis=1, keepdims=True)
        calibrated = np.where(row_sums > 0, calibrated / row_sums, 1.0 / calibrated.shape[1])

        return calibrated

    def transform_single(self, proba: np.ndarray) -> np.ndarray:
        """Калибровать одно предсказание."""
        return self.transform(proba.reshape(1, -1))[0]

    def _brier_score(
        self,
        y_proba: np.ndarray,
        y_true: np.ndarray,
    ) -> float:
        """Рассчитать Brier score."""
        n_samples = len(y_true)
        n_classes = y_proba.shape[1]

        # One-hot encoding
        y_one_hot = np.zeros((n_samples, n_classes))
        y_one_hot[np.arange(n_samples), y_true] = 1

        # Brier score
        return np.mean(np.sum((y_proba - y_one_hot) ** 2, axis=1))

    def _expected_calibration_error(
        self,
        y_proba: np.ndarray,
        y_true: np.ndarray,
        n_bins: int = 10,
    ) -> float:
        """
        Рассчитать Expected Calibration Error (ECE).
        
        ECE - это взвешенное среднее разницы между
        confidence и accuracy в каждом бине.
        """
        # Берём max probability как confidence
        confidences = y_proba.max(axis=1)
        predictions = y_proba.argmax(axis=1)
        accuracies = (predictions == y_true).astype(float)

        bin_boundaries = np.linspace(0, 1, n_bins + 1)
        ece = 0.0

        for i in range(n_bins):
            in_bin = (confidences > bin_boundaries[i]) & (confidences <= bin_boundaries[i + 1])
            prop_in_bin = in_bin.mean()

            if prop_in_bin > 0:
                avg_confidence = confidences[in_bin].mean()
                avg_accuracy = accuracies[in_bin].mean()
                ece += np.abs(avg_accuracy - avg_confidence) * prop_in_bin

        return ece

    def _reliability_curve(
        self,
        y_proba: np.ndarray,
        y_true: np.ndarray,
        n_bins: int = 10,
    ) -> dict[str, list[float]]:
        """Построить reliability curve."""
        confidences = y_proba.max(axis=1)
        predictions = y_proba.argmax(axis=1)
        accuracies = (predictions == y_true).astype(float)

        bin_boundaries = np.linspace(0, 1, n_bins + 1)
        bin_confidences = []
        bin_accuracies = []
        bin_counts = []

        for i in range(n_bins):
            in_bin = (confidences > bin_boundaries[i]) & (confidences <= bin_boundaries[i + 1])

            if in_bin.sum() > 0:
                bin_confidences.append(confidences[in_bin].mean())
                bin_accuracies.append(accuracies[in_bin].mean())
                bin_counts.append(int(in_bin.sum()))
            else:
                bin_confidences.append((bin_boundaries[i] + bin_boundaries[i + 1]) / 2)
                bin_accuracies.append(0.0)
                bin_counts.append(0)

        return {
            "confidence": bin_confidences,
            "accuracy": bin_accuracies,
            "count": bin_counts,
        }


def calibrate_model_probabilities(
    model: Any,
    X_val: np.ndarray,
    y_val: np.ndarray,
    method: str = "isotonic",
) -> ConfidenceCalibrator:
    """
    Калибровать вероятности модели.
    
    Args:
        model: обученная модель с predict_proba
        X_val: валидационные фичи
        y_val: валидационные метки
        method: метод калибровки
    
    Returns:
        обученный ConfidenceCalibrator
    """
    y_proba = model.predict_proba(X_val)

    calibrator = ConfidenceCalibrator(method=method)
    result = calibrator.fit(y_proba, y_val)

    logger.info(f"Calibration result: ECE improved from {result.original_ece:.4f} to {result.calibrated_ece:.4f}")

    return calibrator


class CalibratedModel:
    """
    Обёртка для модели с калиброванными вероятностями.
    
    Применяет калибровку автоматически при predict_proba.
    """

    def __init__(
        self,
        model: Any,
        calibrator: ConfidenceCalibrator,
    ) -> None:
        self._model = model
        self._calibrator = calibrator

    def predict(self, X: np.ndarray) -> np.ndarray:
        """Предсказать классы."""
        return self._model.predict(X)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Предсказать калиброванные вероятности."""
        raw_proba = self._model.predict_proba(X)
        return self._calibrator.transform(raw_proba)

    def __getattr__(self, name: str) -> Any:
        """Делегируем все остальные атрибуты модели."""
        return getattr(self._model, name)





