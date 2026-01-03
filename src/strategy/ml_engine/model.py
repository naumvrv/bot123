"""
ML модели для классификации сигналов.

Улучшения:
- Расширенный MLDecision с decision_score и risk_level
- Regularization (lambda_l1/l2)
- Class weights для асимметричных ошибок
- Интеграция с AdaptiveThreshold и ConfidenceAdjuster
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.utils.class_weight import compute_class_weight

from src.backtesting.metrics import ClassificationMetrics, calculate_metrics
from src.config import SignalDirection, get_logger, get_settings
from src.common.types import JsonObject

if TYPE_CHECKING:
    from typing import Any as ExternalEstimator  # sklearn/lightgbm estimators
    from src.strategy.ml_engine.threshold_manager import AdaptiveThresholdManager
    from src.strategy.ml_engine.confidence_adjuster import ConfidenceAdjuster
    from src.strategy.ml_engine.decision_logger import DecisionLogger

logger = get_logger(__name__)

# LightGBM может быть не установлен
try:
    import lightgbm as lgb

    LIGHTGBM_AVAILABLE = True
except ImportError:
    LIGHTGBM_AVAILABLE = False
    logger.warning("LightGBM not available, using RandomForest only")


@dataclass
class MLDecision:
    """
    Результат инференса ML модели.
    
    Расширенная версия с:
    - decision_score: confidence - threshold (положительный = торгуем)
    - adjusted_confidence: скорректированный confidence
    - risk_level: уровень риска [0, 1]
    - expected_outcome: ожидаемые метрики
    """

    direction: SignalDirection
    confidence: float  # Raw confidence от модели
    probabilities: dict[str, float]  # {"HOLD": 0.2, "BUY": 0.7, "SELL": 0.1}
    model_version: str

    # Новые поля
    adjusted_confidence: float | None = None  # После корректировки
    threshold_used: float | None = None       # Порог для данного контекста
    decision_score: float | None = None       # adjusted_conf - threshold (>0 = trade)
    risk_level: float | None = None           # [0, 1], где 1 = высокий риск
    expected_win_rate: float | None = None    # Ожидаемый win rate
    expected_move: float | None = None        # Ожидаемое движение (%)

    def should_trade(self) -> bool:
        """Следует ли открывать позицию."""
        if self.direction in (SignalDirection.HOLD, SignalDirection.NO_TRADE):
            return False
        if self.decision_score is not None:
            return self.decision_score > 0
        return True

    def to_dict(self) -> JsonObject:
        """Преобразовать в словарь."""
        return {
            "direction": self.direction.value,
            "confidence": self.confidence,
            "adjusted_confidence": self.adjusted_confidence,
            "threshold_used": self.threshold_used,
            "decision_score": self.decision_score,
            "risk_level": self.risk_level,
            "expected_win_rate": self.expected_win_rate,
            "expected_move": self.expected_move,
            "probabilities": self.probabilities,
            "model_version": self.model_version,
        }


@dataclass
class TrainResult:
    """Результат обучения модели."""

    model_version: str
    model_type: str
    metrics: ClassificationMetrics
    train_params: JsonObject  # kwargs from external libraries
    train_start: datetime
    train_end: datetime
    artifact_path: str

    # Новые поля
    class_weights_used: dict[int, float] | None = None
    regularization: dict[str, float] | None = None


@dataclass
class ModelConfig:
    """Конфигурация модели."""

    # Regularization
    lambda_l1: float = 0.01
    lambda_l2: float = 0.01

    # Class weights (для асимметричных ошибок)
    # Ошибка в направлении (BUY вместо SELL) хуже, чем HOLD
    use_class_weights: bool = True
    class_weight_mode: Literal["balanced", "custom", "none"] = "balanced"
    custom_weights: dict[int, float] = field(default_factory=lambda: {
        0: 0.8,   # HOLD — меньше штраф
        1: 1.2,   # BUY — больше штраф за ошибку
        2: 1.2,   # SELL — больше штраф за ошибку
    })

    # LightGBM специфичные
    num_leaves: int = 31
    learning_rate: float = 0.05
    feature_fraction: float = 0.8
    bagging_fraction: float = 0.8
    bagging_freq: int = 5
    min_data_in_leaf: int = 20
    max_depth: int = -1  # -1 = no limit


class MLModel:
    """Обёртка над ML моделью с адаптивным confidence."""

    def __init__(
        self,
        model_type: Literal["lightgbm", "random_forest"] = "lightgbm",
        version: str | None = None,
        config: ModelConfig | None = None,
        threshold_manager: "AdaptiveThresholdManager | None" = None,
        confidence_adjuster: "ConfidenceAdjuster | None" = None,
        decision_logger: "DecisionLogger | None" = None,
    ) -> None:
        """
        Args:
            model_type: тип модели ("lightgbm" или "random_forest")
            version: версия модели
            config: конфигурация модели
            threshold_manager: менеджер порогов (опционально)
            confidence_adjuster: корректор confidence (опционально)
            decision_logger: логгер решений (опционально)
        """
        self.model_type = model_type
        self.version = version or f"v{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}"
        self.config = config or ModelConfig()
        self._model: Any = None  # Any: external estimator (sklearn/lightgbm)
        self._is_fitted = False
        self._class_weights: dict[int, float] | None = None

        settings = get_settings()
        self._confidence_threshold = settings.default_confidence_threshold

        # Components (передаются явно или None)
        self._threshold_manager = threshold_manager
        self._confidence_adjuster = confidence_adjuster
        self._decision_logger = decision_logger

    @property
    def is_fitted(self) -> bool:
        return self._is_fitted

    @property
    def threshold_manager(self) -> "AdaptiveThresholdManager | None":
        """Get threshold manager (может быть None если не передан)."""
        return self._threshold_manager

    @property
    def confidence_adjuster(self) -> "ConfidenceAdjuster | None":
        """Get confidence adjuster (может быть None если не передан)."""
        return self._confidence_adjuster

    @property
    def decision_logger(self) -> "DecisionLogger | None":
        """Get decision logger (может быть None если не передан)."""
        return self._decision_logger

    def train(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        X_val: np.ndarray | None = None,
        y_val: np.ndarray | None = None,
        **kwargs: Any,  # Any: kwargs for external libraries (sklearn/lightgbm)
    ) -> ClassificationMetrics:
        """
        Обучить модель.

        Args:
            X_train: фичи для обучения
            y_train: метки для обучения
            X_val: фичи для валидации
            y_val: метки для валидации
            **kwargs: дополнительные параметры модели

        Returns:
            ClassificationMetrics
        """
        # Вычисляем class weights
        self._class_weights = self._compute_class_weights(y_train)

        if self.model_type == "lightgbm" and LIGHTGBM_AVAILABLE:
            return self._train_lightgbm(X_train, y_train, X_val, y_val, **kwargs)
        else:
            return self._train_random_forest(X_train, y_train, X_val, y_val, **kwargs)

    def _compute_class_weights(self, y: np.ndarray) -> dict[int, float]:
        """Вычислить веса классов."""
        if not self.config.use_class_weights:
            return {0: 1.0, 1: 1.0, 2: 1.0}

        if self.config.class_weight_mode == "none":
            return {0: 1.0, 1: 1.0, 2: 1.0}

        if self.config.class_weight_mode == "custom":
            return self.config.custom_weights

        # balanced
        classes = np.unique(y)
        weights = compute_class_weight("balanced", classes=classes, y=y)
        return {int(c): float(w) for c, w in zip(classes, weights)}

    def _train_lightgbm(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        X_val: np.ndarray | None = None,
        y_val: np.ndarray | None = None,
        **kwargs: Any,  # Any: kwargs for lightgbm params
    ) -> ClassificationMetrics:
        """Обучить LightGBM с regularization и class weights."""

        # Базовые параметры
        params = {
            "objective": "multiclass",
            "num_class": 3,
            "metric": "multi_logloss",
            "boosting_type": "gbdt",
            "num_leaves": self.config.num_leaves,
            "learning_rate": self.config.learning_rate,
            "feature_fraction": self.config.feature_fraction,
            "bagging_fraction": self.config.bagging_fraction,
            "bagging_freq": self.config.bagging_freq,
            "min_data_in_leaf": self.config.min_data_in_leaf,
            "max_depth": self.config.max_depth,
            # Regularization (новое)
            "lambda_l1": self.config.lambda_l1,
            "lambda_l2": self.config.lambda_l2,
            "verbose": -1,
            "random_state": 42,
            **kwargs,
        }

        # Применяем class weights через sample weights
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
            self._model = lgb.train(
                params,
                train_data,
                num_boost_round=500,
                valid_sets=[train_data, val_data],
                valid_names=["train", "val"],
                callbacks=callbacks,
            )
        else:
            self._model = lgb.train(
                params,
                train_data,
                num_boost_round=500,
            )

        self._is_fitted = True

        logger.info(
            f"LightGBM trained with lambda_l1={self.config.lambda_l1}, "
            f"lambda_l2={self.config.lambda_l2}, class_weights={self._class_weights}"
        )

        # Оцениваем на валидации или train
        X_eval = X_val if X_val is not None else X_train
        y_eval = y_val if y_val is not None else y_train

        y_proba = self._model.predict(X_eval)
        y_pred = np.argmax(y_proba, axis=1)

        return calculate_metrics(y_eval, y_pred, y_proba)

    def _train_random_forest(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        X_val: np.ndarray | None = None,
        y_val: np.ndarray | None = None,
        **kwargs: Any,  # Any: kwargs for RandomForest params
    ) -> ClassificationMetrics:
        """Обучить RandomForest."""

        # Class weight для RF
        class_weight_param = None
        if self.config.use_class_weights:
            if self.config.class_weight_mode == "balanced":
                class_weight_param = "balanced"
            elif self.config.class_weight_mode == "custom":
                class_weight_param = self.config.custom_weights

        params = {
            "n_estimators": 100,
            "max_depth": 10,
            "min_samples_split": 5,
            "min_samples_leaf": 2,
            "class_weight": class_weight_param,
            "random_state": 42,
            "n_jobs": -1,
            **kwargs,
        }

        self._model = RandomForestClassifier(**params)
        self._model.fit(X_train, y_train)
        self._is_fitted = True

        # Оцениваем
        X_eval = X_val if X_val is not None else X_train
        y_eval = y_val if y_val is not None else y_train

        y_pred = self._model.predict(X_eval)
        y_proba = self._model.predict_proba(X_eval)

        return calculate_metrics(y_eval, y_pred, y_proba)

    def predict(self, X: np.ndarray) -> np.ndarray:
        """
        Предсказать метки.

        Args:
            X: фичи

        Returns:
            массив меток (0, 1, 2)
        """
        if not self._is_fitted:
            raise RuntimeError("Model is not fitted")

        if self.model_type == "lightgbm" and LIGHTGBM_AVAILABLE:
            proba = self._model.predict(X)
            return np.argmax(proba, axis=1)
        else:
            return self._model.predict(X)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """
        Предсказать вероятности классов.

        Args:
            X: фичи

        Returns:
            массив вероятностей (N x 3)
        """
        if not self._is_fitted:
            raise RuntimeError("Model is not fitted")

        if self.model_type == "lightgbm" and LIGHTGBM_AVAILABLE:
            return self._model.predict(X)
        else:
            return self._model.predict_proba(X)

    def predict_decision(
        self,
        features: np.ndarray,
        symbol: str | None = None,
        timeframe: str | None = None,
        regime_trend: int | None = None,
        regime_volatility: int | None = None,
        symbol_group: int | None = None,
        use_adaptive: bool = True,
    ) -> MLDecision:
        """
        Сделать предсказание с полным контекстом.

        Args:
            features: фичи для одного примера (1D array)
            symbol: торговая пара (для адаптивного threshold)
            timeframe: таймфрейм
            regime_trend: режим тренда (1=UP, -1=DOWN, 0=RANGE)
            regime_volatility: режим волатильности (1=HIGH, -1=LOW, 0=NORMAL)
            symbol_group: группа символа
            use_adaptive: использовать адаптивный threshold и confidence

        Returns:
            MLDecision с полной информацией
        """
        if features.ndim == 1:
            features = features.reshape(1, -1)

        proba = self.predict_proba(features)[0]

        # Confidence = max(P(BUY), P(SELL))
        raw_confidence = max(proba[1], proba[2])

        # Определяем направление по raw probabilities
        pred = np.argmax(proba)
        raw_direction = {
            0: SignalDirection.HOLD,
            1: SignalDirection.BUY,
            2: SignalDirection.SELL
        }[pred]

        # Инициализируем значения по умолчанию
        adjusted_confidence = raw_confidence
        threshold_used = self._confidence_threshold
        decision_score = None
        risk_level = None
        expected_win_rate = None
        expected_move = None
        final_direction = raw_direction

        # Применяем адаптивную логику если контекст предоставлен и зависимости доступны
        if use_adaptive and all(v is not None for v in [
            symbol, timeframe, regime_trend, regime_volatility, symbol_group
        ]) and self.threshold_manager is not None and self.confidence_adjuster is not None:
            try:
                # Адаптивный threshold
                threshold_used = self.threshold_manager.get_threshold_for_context(
                    symbol=symbol,
                    regime_trend=regime_trend,
                    regime_volatility=regime_volatility,
                    timeframe=timeframe,
                )

                # Корректировка confidence
                adjustment = self.confidence_adjuster.adjust_confidence(
                    raw_confidence=raw_confidence,
                    regime_trend=regime_trend,
                    regime_volatility=regime_volatility,
                    symbol_group=symbol_group,
                    timeframe=timeframe,
                )
                adjusted_confidence = adjustment.adjusted_confidence

                # Decision score
                decision_score = adjusted_confidence - threshold_used

                # Ожидаемые исходы
                expected = self.confidence_adjuster.get_expected_outcome(
                    adjusted_confidence=adjusted_confidence,
                    regime_trend=regime_trend,
                    regime_volatility=regime_volatility,
                )
                expected_win_rate = expected["expected_win_rate"]
                expected_move = expected["expected_move"]
                risk_level = expected["risk_level"]

                # Логируем решение (если logger доступен)
                if self.decision_logger is not None:
                    self.decision_logger.log_decision(
                        symbol=symbol,
                        timeframe=timeframe,
                        regime_trend=regime_trend,
                        regime_volatility=regime_volatility,
                        symbol_group=symbol_group,
                        predicted_direction=raw_direction,
                        confidence=raw_confidence,
                        adjusted_confidence=adjusted_confidence,
                        threshold_used=threshold_used,
                        probabilities={
                            "HOLD": float(proba[0]),
                            "BUY": float(proba[1]),
                            "SELL": float(proba[2]),
                        },
                        model_version=self.version,
                    )

            except Exception as e:
                logger.warning(f"Failed to apply adaptive logic: {e}")

        # Финальное решение с разделением HOLD и NO_TRADE
        # HOLD: модель предсказала класс HOLD (pred_class == 0)
        # NO_TRADE: модель предсказала BUY/SELL, но confidence < threshold
        effective_confidence = adjusted_confidence
        effective_threshold = threshold_used

        if raw_direction == SignalDirection.HOLD:
            # Модель явно предсказала HOLD как класс
            final_direction = SignalDirection.HOLD
        elif effective_confidence < effective_threshold:
            # Модель предсказала BUY/SELL, но с низкой уверенностью
            final_direction = SignalDirection.NO_TRADE
        elif decision_score is not None and decision_score < 0:
            # После корректировки решение отрицательное
            final_direction = SignalDirection.NO_TRADE
        else:
            # Уверенное предсказание BUY/SELL
            final_direction = raw_direction

        return MLDecision(
            direction=final_direction,
            confidence=raw_confidence,
            adjusted_confidence=adjusted_confidence,
            threshold_used=threshold_used,
            decision_score=decision_score,
            risk_level=risk_level,
            expected_win_rate=expected_win_rate,
            expected_move=expected_move,
            probabilities={
                "HOLD": float(proba[0]),
                "BUY": float(proba[1]),
                "SELL": float(proba[2]),
            },
            model_version=self.version,
        )

    def predict_decision_simple(self, features: np.ndarray) -> MLDecision:
        """
        Упрощённое предсказание без адаптивной логики (для обратной совместимости).
        """
        return self.predict_decision(features, use_adaptive=False)

    def save(self, path: str | Path) -> str:
        """
        Сохранить модель.

        Args:
            path: путь к директории

        Returns:
            полный путь к файлу
        """
        if not self._is_fitted:
            raise RuntimeError("Model is not fitted")

        path = Path(path)
        path.mkdir(parents=True, exist_ok=True)

        filename = f"{self.model_type}_{self.version}.joblib"
        full_path = path / filename

        joblib.dump(
            {
                "model": self._model,
                "model_type": self.model_type,
                "version": self.version,
                "config": self.config,
                "class_weights": self._class_weights,
            },
            full_path,
        )

        logger.info(f"Model saved to {full_path}")
        return str(full_path)

    @classmethod
    def load(
        cls,
        path: str | Path,
        threshold_manager: "AdaptiveThresholdManager | None" = None,
        confidence_adjuster: "ConfidenceAdjuster | None" = None,
        decision_logger: "DecisionLogger | None" = None,
    ) -> MLModel:
        """
        Загрузить модель.

        Args:
            path: путь к файлу модели
            threshold_manager: менеджер порогов (опционально)
            confidence_adjuster: корректор confidence (опционально)
            decision_logger: логгер решений (опционально)

        Returns:
            MLModel
        """
        data = joblib.load(path)

        config = data.get("config", ModelConfig())

        model = cls(
            model_type=data["model_type"],
            version=data["version"],
            config=config,
            threshold_manager=threshold_manager,
            confidence_adjuster=confidence_adjuster,
            decision_logger=decision_logger,
        )
        model._model = data["model"]
        model._is_fitted = True
        model._class_weights = data.get("class_weights")

        logger.info(f"Model loaded from {path}")
        return model


def train_model(
    X: np.ndarray,
    y: np.ndarray,
    model_type: Literal["lightgbm", "random_forest"] = "lightgbm",
    save_path: str | None = None,
    config: ModelConfig | None = None,
    **kwargs: Any,  # Any: kwargs for model training params
) -> tuple[MLModel, TrainResult]:
    """
    Обучить модель с time-based split.

    Args:
        X: фичи
        y: метки
        model_type: тип модели
        save_path: путь для сохранения
        config: конфигурация модели
        **kwargs: параметры модели

    Returns:
        (модель, результат обучения)
    """
    settings = get_settings()

    # Time-based split
    n = len(X)
    train_end = int(n * 0.6)
    val_end = int(n * 0.8)

    X_train, y_train = X[:train_end], y[:train_end]
    X_val, y_val = X[train_end:val_end], y[train_end:val_end]
    # X_test, y_test = X[val_end:], y[val_end:]  # Не используется

    # Обучаем
    model = MLModel(model_type=model_type, config=config)
    metrics = model.train(X_train, y_train, X_val, y_val, **kwargs)

    # Сохраняем
    if save_path is None:
        save_path = settings.model_path

    artifact_path = model.save(save_path)

    result = TrainResult(
        model_version=model.version,
        model_type=model_type,
        metrics=metrics,
        train_params=kwargs,
        train_start=datetime.now(UTC),
        train_end=datetime.now(UTC),
        artifact_path=artifact_path,
        class_weights_used=model._class_weights,
        regularization={
            "lambda_l1": model.config.lambda_l1,
            "lambda_l2": model.config.lambda_l2,
        },
    )

    return model, result


def load_model(
    path: str | Path,
    threshold_manager: "AdaptiveThresholdManager | None" = None,
    confidence_adjuster: "ConfidenceAdjuster | None" = None,
    decision_logger: "DecisionLogger | None" = None,
) -> MLModel:
    """
    Загрузить модель из файла.
    
    Args:
        path: путь к файлу модели
        threshold_manager: менеджер порогов (опционально)
        confidence_adjuster: корректор confidence (опционально)
        decision_logger: логгер решений (опционально)
    
    Returns:
        MLModel
    """
    return MLModel.load(
        path,
        threshold_manager=threshold_manager,
        confidence_adjuster=confidence_adjuster,
        decision_logger=decision_logger,
    )


async def load_model_async(path: str | Path) -> MLModel:
    """
    Асинхронно загрузить модель из файла.
    
    Запускает блокирующую операцию в executor, 
    чтобы не блокировать event loop.
    
    Args:
        path: путь к файлу модели
        
    Returns:
        Загруженная MLModel
    """
    import asyncio
    
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, load_model, path)
