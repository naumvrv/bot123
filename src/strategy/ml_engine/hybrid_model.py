"""
Гибридная ML модель с Classifier + Regressor.

Классификатор: LightGBM для direction (BUY/SELL/HOLD)
Регрессор: LightGBM для expected_move (% ожидаемого движения)

Позволяет предсказывать не только направление, но и величину ожидаемого движения.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.utils.class_weight import compute_class_weight

from src.backtesting.metrics import ClassificationMetrics, calculate_metrics
from src.config import FEATURE_NAMES, SignalDirection, get_logger, get_settings

logger = get_logger(__name__)

# LightGBM может быть не установлен
try:
    import lightgbm as lgb
    LIGHTGBM_AVAILABLE = True
except ImportError:
    LIGHTGBM_AVAILABLE = False
    logger.warning("LightGBM not available, using RandomForest only")


@dataclass
class HybridDecision:
    """
    Результат гибридной модели.
    
    Включает:
    - direction: направление (BUY/SELL/HOLD/NO_TRADE)
    - confidence: уверенность модели
    - expected_move: ожидаемое % движение (от регрессора)
    - risk_level: уровень риска
    """

    direction: SignalDirection
    confidence: float
    probabilities: dict[str, float]
    expected_move: float  # % ожидаемого движения
    risk_level: float  # 0-1
    model_version: str

    # Опциональные поля
    adjusted_confidence: float | None = None
    threshold_used: float | None = None
    decision_score: float | None = None

    def should_trade(self) -> bool:
        """Следует ли открывать позицию."""
        if self.direction in (SignalDirection.HOLD, SignalDirection.NO_TRADE):
            return False
        if self.decision_score is not None:
            return self.decision_score > 0
        return True

    def get_quality_score(self) -> float:
        """
        Интегральный score качества сигнала.
        
        Учитывает confidence, expected_move, risk_level.
        """
        score = 0.0

        # Confidence contribution
        score += self.confidence * 2

        # Expected move contribution (положительный = хорошо)
        if self.expected_move > 0:
            score += min(self.expected_move / 3, 1.0) * 1.5

        # Risk penalty (высокий риск = плохо)
        score -= self.risk_level * 1.0

        return score

    def to_dict(self) -> dict[str, Any]:
        """Преобразовать в словарь."""
        return {
            "direction": self.direction.value,
            "confidence": self.confidence,
            "adjusted_confidence": self.adjusted_confidence,
            "threshold_used": self.threshold_used,
            "decision_score": self.decision_score,
            "expected_move": self.expected_move,
            "risk_level": self.risk_level,
            "probabilities": self.probabilities,
            "model_version": self.model_version,
        }


@dataclass
class HybridTrainResult:
    """Результат обучения гибридной модели."""

    model_version: str
    classifier_metrics: ClassificationMetrics
    regressor_metrics: dict[str, float]  # MSE, MAE, R2
    train_start: datetime
    train_end: datetime
    artifact_path: str


@dataclass
class HybridModelConfig:
    """Конфигурация гибридной модели."""

    # Classifier params
    classifier_num_leaves: int = 31
    classifier_learning_rate: float = 0.05
    classifier_lambda_l1: float = 0.01
    classifier_lambda_l2: float = 0.01

    # Regressor params
    regressor_num_leaves: int = 31
    regressor_learning_rate: float = 0.03
    regressor_lambda_l1: float = 0.01
    regressor_lambda_l2: float = 0.01

    # Common
    feature_fraction: float = 0.8
    bagging_fraction: float = 0.8
    bagging_freq: int = 5

    # Class weights
    use_class_weights: bool = True


class HybridMLModel:
    """
    Гибридная ML модель: Classifier + Regressor.
    
    - Classifier: предсказывает direction (BUY/SELL/HOLD)
    - Regressor: предсказывает expected_move (%)
    """

    def __init__(
        self,
        version: str | None = None,
        config: HybridModelConfig | None = None,
    ) -> None:
        self.version = version or f"hybrid_v{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}"
        self.config = config or HybridModelConfig()

        self._classifier: Any = None
        self._regressor: Any = None
        self._is_fitted = False
        self._class_weights: dict[int, float] | None = None

        settings = get_settings()
        self._confidence_threshold = settings.default_confidence_threshold

    @property
    def is_fitted(self) -> bool:
        return self._is_fitted

    def train(
        self,
        X_train: np.ndarray,
        y_class_train: np.ndarray,
        y_reg_train: np.ndarray,
        X_val: np.ndarray | None = None,
        y_class_val: np.ndarray | None = None,
        y_reg_val: np.ndarray | None = None,
    ) -> tuple[ClassificationMetrics, dict[str, float]]:
        """
        Обучить обе модели.
        
        Args:
            X_train: фичи для обучения
            y_class_train: метки классификации (0, 1, 2)
            y_reg_train: targets регрессии (expected_move)
            X_val: фичи для валидации
            y_class_val: метки для валидации
            y_reg_val: targets регрессии для валидации
        
        Returns:
            (classifier_metrics, regressor_metrics)
        """
        # Вычисляем class weights
        if self.config.use_class_weights:
            classes = np.unique(y_class_train)
            weights = compute_class_weight("balanced", classes=classes, y=y_class_train)
            self._class_weights = {int(c): float(w) for c, w in zip(classes, weights)}

        # Обучаем classifier
        logger.info("Training classifier...")
        classifier_metrics = self._train_classifier(
            X_train, y_class_train, X_val, y_class_val
        )

        # Обучаем regressor (только на BUY/SELL примерах)
        logger.info("Training regressor...")
        mask_train = y_class_train != 0  # Исключаем HOLD
        mask_val = y_class_val != 0 if y_class_val is not None else None

        X_reg_train = X_train[mask_train]
        y_reg_train_filtered = y_reg_train[mask_train]

        X_reg_val = X_val[mask_val] if X_val is not None and mask_val is not None else None
        y_reg_val_filtered = y_reg_val[mask_val] if y_reg_val is not None and mask_val is not None else None

        regressor_metrics = self._train_regressor(
            X_reg_train, y_reg_train_filtered,
            X_reg_val, y_reg_val_filtered,
        )

        self._is_fitted = True

        logger.info(
            f"Hybrid model trained. Classifier accuracy: {classifier_metrics.accuracy:.2%}, "
            f"Regressor MAE: {regressor_metrics.get('mae', 0):.4f}"
        )

        return classifier_metrics, regressor_metrics

    def _train_classifier(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        X_val: np.ndarray | None,
        y_val: np.ndarray | None,
    ) -> ClassificationMetrics:
        """Обучить классификатор."""
        if LIGHTGBM_AVAILABLE:
            return self._train_lgb_classifier(X_train, y_train, X_val, y_val)
        else:
            return self._train_rf_classifier(X_train, y_train, X_val, y_val)

    def _train_lgb_classifier(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        X_val: np.ndarray | None,
        y_val: np.ndarray | None,
    ) -> ClassificationMetrics:
        """Обучить LightGBM classifier."""
        params = {
            "objective": "multiclass",
            "num_class": 3,
            "metric": "multi_logloss",
            "boosting_type": "gbdt",
            "num_leaves": self.config.classifier_num_leaves,
            "learning_rate": self.config.classifier_learning_rate,
            "feature_fraction": self.config.feature_fraction,
            "bagging_fraction": self.config.bagging_fraction,
            "bagging_freq": self.config.bagging_freq,
            "lambda_l1": self.config.classifier_lambda_l1,
            "lambda_l2": self.config.classifier_lambda_l2,
            "verbose": -1,
            "random_state": 42,
        }

        # Sample weights
        sample_weights = None
        if self._class_weights:
            sample_weights = np.array([self._class_weights.get(int(y), 1.0) for y in y_train])

        train_data = lgb.Dataset(X_train, label=y_train, weight=sample_weights)
        callbacks = [lgb.early_stopping(stopping_rounds=50)]

        if X_val is not None and y_val is not None:
            val_weights = None
            if self._class_weights:
                val_weights = np.array([self._class_weights.get(int(y), 1.0) for y in y_val])
            val_data = lgb.Dataset(X_val, label=y_val, weight=val_weights, reference=train_data)

            self._classifier = lgb.train(
                params,
                train_data,
                num_boost_round=500,
                valid_sets=[train_data, val_data],
                valid_names=["train", "val"],
                callbacks=callbacks,
            )
        else:
            self._classifier = lgb.train(
                params,
                train_data,
                num_boost_round=500,
            )

        # Метрики
        X_eval = X_val if X_val is not None else X_train
        y_eval = y_val if y_val is not None else y_train

        y_proba = self._classifier.predict(X_eval)
        y_pred = np.argmax(y_proba, axis=1)

        return calculate_metrics(y_eval, y_pred, y_proba)

    def _train_rf_classifier(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        X_val: np.ndarray | None,
        y_val: np.ndarray | None,
    ) -> ClassificationMetrics:
        """Обучить RandomForest classifier."""
        self._classifier = RandomForestClassifier(
            n_estimators=100,
            max_depth=10,
            class_weight="balanced" if self.config.use_class_weights else None,
            random_state=42,
            n_jobs=-1,
        )
        self._classifier.fit(X_train, y_train)

        X_eval = X_val if X_val is not None else X_train
        y_eval = y_val if y_val is not None else y_train

        y_pred = self._classifier.predict(X_eval)
        y_proba = self._classifier.predict_proba(X_eval)

        return calculate_metrics(y_eval, y_pred, y_proba)

    def _train_regressor(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        X_val: np.ndarray | None,
        y_val: np.ndarray | None,
    ) -> dict[str, float]:
        """Обучить регрессор."""
        if LIGHTGBM_AVAILABLE:
            return self._train_lgb_regressor(X_train, y_train, X_val, y_val)
        else:
            return self._train_rf_regressor(X_train, y_train, X_val, y_val)

    def _train_lgb_regressor(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        X_val: np.ndarray | None,
        y_val: np.ndarray | None,
    ) -> dict[str, float]:
        """Обучить LightGBM regressor."""
        params = {
            "objective": "regression",
            "metric": "mae",
            "boosting_type": "gbdt",
            "num_leaves": self.config.regressor_num_leaves,
            "learning_rate": self.config.regressor_learning_rate,
            "feature_fraction": self.config.feature_fraction,
            "bagging_fraction": self.config.bagging_fraction,
            "bagging_freq": self.config.bagging_freq,
            "lambda_l1": self.config.regressor_lambda_l1,
            "lambda_l2": self.config.regressor_lambda_l2,
            "verbose": -1,
            "random_state": 42,
        }

        train_data = lgb.Dataset(X_train, label=y_train)
        callbacks = [lgb.early_stopping(stopping_rounds=50)]

        if X_val is not None and y_val is not None:
            val_data = lgb.Dataset(X_val, label=y_val, reference=train_data)

            self._regressor = lgb.train(
                params,
                train_data,
                num_boost_round=500,
                valid_sets=[train_data, val_data],
                valid_names=["train", "val"],
                callbacks=callbacks,
            )
        else:
            self._regressor = lgb.train(
                params,
                train_data,
                num_boost_round=500,
            )

        # Метрики
        X_eval = X_val if X_val is not None else X_train
        y_eval = y_val if y_val is not None else y_train

        y_pred = self._regressor.predict(X_eval)

        return self._calculate_regression_metrics(y_eval, y_pred)

    def _train_rf_regressor(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        X_val: np.ndarray | None,
        y_val: np.ndarray | None,
    ) -> dict[str, float]:
        """Обучить RandomForest regressor."""
        self._regressor = RandomForestRegressor(
            n_estimators=100,
            max_depth=10,
            random_state=42,
            n_jobs=-1,
        )
        self._regressor.fit(X_train, y_train)

        X_eval = X_val if X_val is not None else X_train
        y_eval = y_val if y_val is not None else y_train

        y_pred = self._regressor.predict(X_eval)

        return self._calculate_regression_metrics(y_eval, y_pred)

    def _calculate_regression_metrics(
        self,
        y_true: np.ndarray,
        y_pred: np.ndarray,
    ) -> dict[str, float]:
        """Рассчитать метрики регрессии."""
        mse = np.mean((y_true - y_pred) ** 2)
        mae = np.mean(np.abs(y_true - y_pred))

        # R2
        ss_res = np.sum((y_true - y_pred) ** 2)
        ss_tot = np.sum((y_true - np.mean(y_true)) ** 2)
        r2 = 1 - (ss_res / ss_tot) if ss_tot > 0 else 0.0

        return {
            "mse": mse,
            "mae": mae,
            "r2": r2,
            "rmse": np.sqrt(mse),
        }

    def predict_class(self, X: np.ndarray) -> np.ndarray:
        """Предсказать классы."""
        if not self._is_fitted:
            raise RuntimeError("Model is not fitted")

        if LIGHTGBM_AVAILABLE and hasattr(self._classifier, 'predict'):
            proba = self._classifier.predict(X)
            return np.argmax(proba, axis=1)
        else:
            return self._classifier.predict(X)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Предсказать вероятности классов."""
        if not self._is_fitted:
            raise RuntimeError("Model is not fitted")

        if LIGHTGBM_AVAILABLE and hasattr(self._classifier, 'predict'):
            return self._classifier.predict(X)
        else:
            return self._classifier.predict_proba(X)

    def predict_expected_move(self, X: np.ndarray) -> np.ndarray:
        """Предсказать expected_move."""
        if not self._is_fitted:
            raise RuntimeError("Model is not fitted")

        if LIGHTGBM_AVAILABLE and hasattr(self._regressor, 'predict'):
            return self._regressor.predict(X)
        else:
            return self._regressor.predict(X)

    def predict_hybrid(
        self,
        features: np.ndarray,
        threshold: float | None = None,
    ) -> HybridDecision:
        """
        Полное гибридное предсказание.
        
        Args:
            features: фичи (1D или 2D array)
            threshold: порог confidence
        
        Returns:
            HybridDecision
        """
        if features.ndim == 1:
            features = features.reshape(1, -1)

        threshold = threshold or self._confidence_threshold

        # Classification
        proba = self.predict_proba(features)[0]
        pred_class = np.argmax(proba)

        # Raw direction
        raw_direction = {
            0: SignalDirection.HOLD,
            1: SignalDirection.BUY,
            2: SignalDirection.SELL,
        }[pred_class]

        # Confidence
        if pred_class == 0:
            confidence = proba[0]
        else:
            confidence = max(proba[1], proba[2])

        # Expected move (от регрессора)
        expected_move = float(self.predict_expected_move(features)[0])

        # Risk level (из фич)
        risk_level = self._calculate_risk_level(features)

        # Final direction with threshold
        if raw_direction == SignalDirection.HOLD:
            final_direction = SignalDirection.HOLD
        elif confidence < threshold:
            final_direction = SignalDirection.NO_TRADE
        else:
            final_direction = raw_direction

        return HybridDecision(
            direction=final_direction,
            confidence=confidence,
            probabilities={
                "HOLD": float(proba[0]),
                "BUY": float(proba[1]),
                "SELL": float(proba[2]),
            },
            expected_move=expected_move,
            risk_level=risk_level,
            model_version=self.version,
            threshold_used=threshold,
            decision_score=confidence - threshold if final_direction in (SignalDirection.BUY, SignalDirection.SELL) else None,
        )

    def _calculate_risk_level(self, features: np.ndarray) -> float:
        """
        Рассчитать risk level из фич.
        
        Использует:
        - ATR percentile (индекс 8 в FEATURE_NAMES)
        - Regime volatility (индекс 15 в FEATURE_NAMES)
        """
        try:
            atr_pct_idx = FEATURE_NAMES.index("atr_percentile")
            regime_vol_idx = FEATURE_NAMES.index("regime_vol")

            atr_pct = features[0, atr_pct_idx] if features.ndim == 2 else features[atr_pct_idx]
            regime_vol = features[0, regime_vol_idx] if features.ndim == 2 else features[regime_vol_idx]

            # Базовый риск от ATR percentile
            base_risk = float(atr_pct)

            # Корректировка по режиму volatility
            if regime_vol == 1:  # HIGH
                base_risk *= 1.2
            elif regime_vol == -1:  # LOW
                base_risk *= 0.8

            return max(0.0, min(1.0, base_risk))

        except (ValueError, IndexError):
            return 0.5  # Default risk

    def save(self, path: str | Path) -> str:
        """Сохранить модель."""
        if not self._is_fitted:
            raise RuntimeError("Model is not fitted")

        path = Path(path)
        path.mkdir(parents=True, exist_ok=True)

        filename = f"hybrid_{self.version}.joblib"
        full_path = path / filename

        joblib.dump(
            {
                "classifier": self._classifier,
                "regressor": self._regressor,
                "version": self.version,
                "config": self.config,
                "class_weights": self._class_weights,
            },
            full_path,
        )

        logger.info(f"Hybrid model saved to {full_path}")
        return str(full_path)

    @classmethod
    def load(cls, path: str | Path) -> HybridMLModel:
        """Загрузить модель."""
        data = joblib.load(path)

        model = cls(
            version=data["version"],
            config=data.get("config", HybridModelConfig()),
        )
        model._classifier = data["classifier"]
        model._regressor = data["regressor"]
        model._class_weights = data.get("class_weights")
        model._is_fitted = True

        logger.info(f"Hybrid model loaded from {path}")
        return model


def train_hybrid_model(
    X: np.ndarray,
    y_class: np.ndarray,
    y_reg: np.ndarray,
    save_path: str | None = None,
    config: HybridModelConfig | None = None,
) -> tuple[HybridMLModel, HybridTrainResult]:
    """
    Обучить гибридную модель с time-based split.
    
    Args:
        X: фичи
        y_class: метки классификации
        y_reg: targets регрессии (expected_move)
        save_path: путь для сохранения
        config: конфигурация модели
    
    Returns:
        (модель, результат обучения)
    """
    settings = get_settings()

    # Time-based split
    n = len(X)
    train_end = int(n * 0.6)
    val_end = int(n * 0.8)

    X_train, y_class_train, y_reg_train = X[:train_end], y_class[:train_end], y_reg[:train_end]
    X_val, y_class_val, y_reg_val = X[train_end:val_end], y_class[train_end:val_end], y_reg[train_end:val_end]

    # Обучаем
    model = HybridMLModel(config=config)
    classifier_metrics, regressor_metrics = model.train(
        X_train, y_class_train, y_reg_train,
        X_val, y_class_val, y_reg_val,
    )

    # Сохраняем
    if save_path is None:
        save_path = settings.model_path

    artifact_path = model.save(save_path)

    result = HybridTrainResult(
        model_version=model.version,
        classifier_metrics=classifier_metrics,
        regressor_metrics=regressor_metrics,
        train_start=datetime.now(UTC),
        train_end=datetime.now(UTC),
        artifact_path=artifact_path,
    )

    return model, result


