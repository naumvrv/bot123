"""
Адаптивный ансамбль с мета-обучением.

Архитектура:
- Level 0: Базовые модели (LightGBM, XGBoost, CatBoost, RandomForest)
- Level 1: Meta-learner (стекинг)
- Adaptive: Веса моделей меняются в зависимости от рыночного режима
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import joblib
import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin, clone
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict

from src.config import SignalDirection, get_logger
from src.strategy.ml_engine.automl import AutoMLResult, EnsembleConfig, ModelConfig

logger = get_logger(__name__)


@dataclass
class EnsembleDecision:
    """Результат предсказания ансамбля."""

    direction: SignalDirection
    confidence: float
    probabilities: dict[str, float]
    model_contributions: dict[str, float]  # вклад каждой модели
    regime: str | None
    model_version: str


@dataclass
class TrainedModel:
    """Обученная модель."""

    name: str
    model: Any
    weight: float = 1.0
    metrics: dict[str, float] = field(default_factory=dict)


class AdaptiveEnsemble(BaseEstimator, ClassifierMixin):
    """
    Адаптивный ансамбль с мета-обучением.
    
    Особенности:
    - Stacking с мета-learner
    - Адаптивные веса в зависимости от режима рынка
    - Поддержка разных базовых моделей
    """

    def __init__(
        self,
        config: EnsembleConfig | None = None,
        use_stacking: bool = True,
        meta_learner_type: Literal["logistic", "lgbm"] = "logistic",
        random_state: int = 42,
        cv_folds: int = 5,
    ) -> None:
        self.config = config
        self.use_stacking = use_stacking
        self.meta_learner_type = meta_learner_type
        self.random_state = random_state
        self.cv_folds = cv_folds

        self.base_models: list[TrainedModel] = []
        self.meta_learner: Any = None
        self.regime_weights: dict[int, np.ndarray] = {}  # regime -> weights array

        self._is_fitted = False
        self._version = f"ensemble_v{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}"
        self._classes = np.array([0, 1, 2])  # HOLD, BUY, SELL
        self._n_features = 0

    @property
    def is_fitted(self) -> bool:
        return self._is_fitted

    @property
    def version(self) -> str:
        return self._version

    def fit(
        self,
        X: np.ndarray,
        y: np.ndarray,
        regimes: np.ndarray | None = None,
    ) -> AdaptiveEnsemble:
        """
        Обучить ансамбль.
        
        Args:
            X: фичи (N x features)
            y: метки (N,)
            regimes: режимы рынка для адаптивных весов (N,)
        
        Returns:
            self
        """
        logger.info("Training Adaptive Ensemble...")

        self._n_features = X.shape[1]
        self._classes = np.unique(y)

        # 1. Строим и обучаем базовые модели
        self._build_and_train_base_models(X, y)

        if not self.base_models:
            raise ValueError("No base models were successfully trained")

        # 2. Если используем stacking, обучаем мета-learner
        if self.use_stacking and len(self.base_models) > 1:
            self._train_meta_learner(X, y)

        # 3. Если есть режимы, обучаем адаптивные веса
        if regimes is not None:
            self._train_regime_weights(X, y, regimes)

        self._is_fitted = True
        logger.info(f"Ensemble trained with {len(self.base_models)} models")

        return self

    def _build_and_train_base_models(self, X: np.ndarray, y: np.ndarray) -> None:
        """Создать и обучить базовые модели."""
        self.base_models = []

        if self.config is None:
            # Конфигурация по умолчанию
            self._train_default_models(X, y)
            return

        for model_config in self.config.get_enabled_models():
            try:
                model = self._create_model_from_config(model_config)
                if model is None:
                    continue

                logger.info(f"Training {model_config.model_type}...")
                model.fit(X, y)

                # Оцениваем модель
                y_pred = model.predict(X)
                train_f1 = f1_score(y, y_pred, average='macro')

                self.base_models.append(TrainedModel(
                    name=model_config.model_type,
                    model=model,
                    weight=model_config.weight,
                    metrics={"train_f1": train_f1},
                ))

                logger.info(f"  {model_config.model_type}: train F1={train_f1:.4f}")

            except Exception as e:
                logger.warning(f"Failed to train {model_config.model_type}: {e}")
                continue

    def _train_default_models(self, X: np.ndarray, y: np.ndarray) -> None:
        """Обучить модели по умолчанию."""
        try:
            import lightgbm as lgb

            lgbm_model = lgb.LGBMClassifier(
                objective="multiclass",
                num_class=3,
                n_estimators=200,
                learning_rate=0.05,
                num_leaves=31,
                max_depth=8,
                class_weight="balanced",
                random_state=self.random_state,
                verbose=-1,
                n_jobs=-1,
            )
            lgbm_model.fit(X, y)

            y_pred = lgbm_model.predict(X)
            train_f1 = f1_score(y, y_pred, average='macro')

            self.base_models.append(TrainedModel(
                name="lightgbm",
                model=lgbm_model,
                weight=0.5,
                metrics={"train_f1": train_f1},
            ))

            logger.info(f"  LightGBM: train F1={train_f1:.4f}")

        except ImportError:
            pass

        # RandomForest как fallback
        rf_model = RandomForestClassifier(
            n_estimators=200,
            max_depth=15,
            min_samples_split=5,
            class_weight="balanced",
            random_state=self.random_state,
            n_jobs=-1,
        )
        rf_model.fit(X, y)

        y_pred = rf_model.predict(X)
        train_f1 = f1_score(y, y_pred, average='macro')

        self.base_models.append(TrainedModel(
            name="random_forest",
            model=rf_model,
            weight=0.5,
            metrics={"train_f1": train_f1},
        ))

        logger.info(f"  RandomForest: train F1={train_f1:.4f}")

    def _create_model_from_config(self, config: ModelConfig):
        """Создать модель из конфигурации."""
        if config.model_type == "lightgbm":
            try:
                import lightgbm as lgb
                return lgb.LGBMClassifier(**config.params)
            except ImportError:
                return None

        elif config.model_type == "xgboost":
            try:
                import xgboost as xgb
                return xgb.XGBClassifier(**config.params)
            except ImportError:
                return None

        elif config.model_type == "catboost":
            try:
                import catboost as cb
                return cb.CatBoostClassifier(**config.params)
            except ImportError:
                return None

        elif config.model_type == "random_forest":
            return RandomForestClassifier(**config.params)

        return None

    def _train_meta_learner(self, X: np.ndarray, y: np.ndarray) -> None:
        """Обучить мета-learner для stacking."""
        logger.info("Training meta-learner...")

        # Получаем out-of-fold предсказания от базовых моделей
        cv = StratifiedKFold(
            n_splits=self.cv_folds,
            shuffle=True,
            random_state=self.random_state,
        )

        n_classes = len(self._classes)
        meta_features = np.zeros((len(X), len(self.base_models) * n_classes))

        for i, trained_model in enumerate(self.base_models):
            # Out-of-fold predictions
            oof_proba = cross_val_predict(
                clone(trained_model.model),
                X, y,
                cv=cv,
                method='predict_proba',
                n_jobs=-1,
            )

            start_idx = i * n_classes
            end_idx = start_idx + n_classes
            meta_features[:, start_idx:end_idx] = oof_proba

        # Обучаем мета-learner
        if self.meta_learner_type == "logistic":
            self.meta_learner = LogisticRegression(
                max_iter=1000,
                class_weight='balanced',
                random_state=self.random_state,
                n_jobs=-1,
            )
        else:
            try:
                import lightgbm as lgb
                self.meta_learner = lgb.LGBMClassifier(
                    n_estimators=100,
                    learning_rate=0.1,
                    max_depth=5,
                    class_weight='balanced',
                    random_state=self.random_state,
                    verbose=-1,
                )
            except ImportError:
                self.meta_learner = LogisticRegression(
                    max_iter=1000,
                    class_weight='balanced',
                    random_state=self.random_state,
                )

        self.meta_learner.fit(meta_features, y)

        y_pred = self.meta_learner.predict(meta_features)
        meta_f1 = f1_score(y, y_pred, average='macro')
        logger.info(f"  Meta-learner: F1={meta_f1:.4f}")

    def _train_regime_weights(
        self,
        X: np.ndarray,
        y: np.ndarray,
        regimes: np.ndarray,
    ) -> None:
        """
        Обучить адаптивные веса для каждого режима.
        
        Для каждого режима находим оптимальные веса моделей.
        """
        logger.info("Training regime-specific weights...")

        unique_regimes = np.unique(regimes)

        for regime in unique_regimes:
            mask = (regimes == regime)
            X_regime = X[mask]
            y_regime = y[mask]

            if len(X_regime) < 50:  # Недостаточно данных
                continue

            # Оптимизируем веса для этого режима
            best_weights = self._optimize_weights_for_regime(X_regime, y_regime)
            self.regime_weights[int(regime)] = best_weights

            logger.info(f"  Regime {regime}: weights={best_weights.round(3)}")

    def _optimize_weights_for_regime(
        self,
        X: np.ndarray,
        y: np.ndarray,
    ) -> np.ndarray:
        """Найти оптимальные веса для режима через grid search."""
        from itertools import product

        n_models = len(self.base_models)

        if n_models == 1:
            return np.array([1.0])

        # Grid search по весам
        weight_options = [0.0, 0.25, 0.5, 0.75, 1.0]
        best_score = -1
        best_weights = np.ones(n_models) / n_models

        for weights in product(weight_options, repeat=n_models):
            weights = np.array(weights)

            if weights.sum() == 0:
                continue

            weights = weights / weights.sum()

            # Предсказываем с этими весами
            predictions = []
            for tm in self.base_models:
                pred = tm.model.predict_proba(X)
                predictions.append(pred)

            ensemble_pred = sum(w * p for w, p in zip(weights, predictions))
            y_pred = np.argmax(ensemble_pred, axis=1)

            score = f1_score(y, y_pred, average='macro')

            if score > best_score:
                best_score = score
                best_weights = weights

        return best_weights

    def predict(self, X: np.ndarray) -> np.ndarray:
        """Предсказать классы."""
        if not self._is_fitted:
            raise RuntimeError("Ensemble is not fitted")

        proba = self.predict_proba(X)
        return np.argmax(proba, axis=1)

    def predict_proba(
        self,
        X: np.ndarray,
        regime: int | None = None,
    ) -> np.ndarray:
        """
        Предсказать вероятности классов.
        
        Args:
            X: фичи
            regime: режим рынка для адаптивных весов
        
        Returns:
            вероятности (N x n_classes)
        """
        if not self._is_fitted:
            raise RuntimeError("Ensemble is not fitted")

        # Получаем предсказания от базовых моделей
        predictions = []
        for tm in self.base_models:
            pred = tm.model.predict_proba(X)
            predictions.append(pred)

        # Если есть мета-learner, используем его
        if self.use_stacking and self.meta_learner is not None:
            meta_features = np.hstack(predictions)
            return self.meta_learner.predict_proba(meta_features)

        # Иначе взвешенное усреднение
        weights = self._get_weights(regime)
        ensemble_pred = sum(w * p for w, p in zip(weights, predictions))

        return ensemble_pred

    def _get_weights(self, regime: int | None) -> np.ndarray:
        """Получить веса для текущего режима."""
        if regime is not None and regime in self.regime_weights:
            return self.regime_weights[regime]

        # Дефолтные веса из конфигурации
        return np.array([tm.weight for tm in self.base_models])

    def predict_decision(
        self,
        features: np.ndarray,
        regime: int | None = None,
        confidence_threshold: float = 0.6,
    ) -> EnsembleDecision:
        """
        Сделать предсказание с полной информацией.
        
        Args:
            features: фичи для одного примера
            regime: режим рынка
            confidence_threshold: порог уверенности
        
        Returns:
            EnsembleDecision
        """
        if features.ndim == 1:
            features = features.reshape(1, -1)

        proba = self.predict_proba(features, regime)[0]

        # Confidence = max(P(BUY), P(SELL))
        confidence = max(proba[1], proba[2])

        # Определяем направление
        if confidence < confidence_threshold:
            direction = SignalDirection.HOLD
        else:
            pred_class = np.argmax(proba)
            direction = {
                0: SignalDirection.HOLD,
                1: SignalDirection.BUY,
                2: SignalDirection.SELL,
            }[pred_class]

        # Вклад каждой модели
        contributions = {}
        for tm in self.base_models:
            model_pred = tm.model.predict_proba(features)[0]
            contributions[tm.name] = float(np.max(model_pred))

        return EnsembleDecision(
            direction=direction,
            confidence=float(confidence),
            probabilities={
                "HOLD": float(proba[0]),
                "BUY": float(proba[1]),
                "SELL": float(proba[2]),
            },
            model_contributions=contributions,
            regime=str(regime) if regime is not None else None,
            model_version=self._version,
        )

    def save(self, path: str | Path) -> str:
        """Сохранить ансамбль."""
        if not self._is_fitted:
            raise RuntimeError("Ensemble is not fitted")

        path = Path(path)
        path.mkdir(parents=True, exist_ok=True)

        filename = f"{self._version}.joblib"
        full_path = path / filename

        data = {
            "version": self._version,
            "config": self.config,
            "base_models": self.base_models,
            "meta_learner": self.meta_learner,
            "regime_weights": self.regime_weights,
            "use_stacking": self.use_stacking,
            "meta_learner_type": self.meta_learner_type,
            "random_state": self.random_state,
            "classes": self._classes,
            "n_features": self._n_features,
        }

        joblib.dump(data, full_path)
        logger.info(f"Ensemble saved to {full_path}")

        return str(full_path)

    @classmethod
    def load(cls, path: str | Path) -> AdaptiveEnsemble:
        """Загрузить ансамбль."""
        data = joblib.load(path)

        ensemble = cls(
            config=data["config"],
            use_stacking=data["use_stacking"],
            meta_learner_type=data["meta_learner_type"],
            random_state=data["random_state"],
        )

        ensemble._version = data["version"]
        ensemble.base_models = data["base_models"]
        ensemble.meta_learner = data["meta_learner"]
        ensemble.regime_weights = data["regime_weights"]
        ensemble._classes = data["classes"]
        ensemble._n_features = data["n_features"]
        ensemble._is_fitted = True

        logger.info(f"Ensemble loaded from {path}")
        return ensemble

    def get_feature_importances(self) -> dict[str, np.ndarray]:
        """Получить важность фичей от каждой модели."""
        importances = {}

        for tm in self.base_models:
            if hasattr(tm.model, 'feature_importances_'):
                importances[tm.name] = tm.model.feature_importances_

        return importances


def create_ensemble_from_automl(
    automl_result: AutoMLResult,
    X: np.ndarray,
    y: np.ndarray,
    regimes: np.ndarray | None = None,
) -> AdaptiveEnsemble:
    """
    Создать и обучить ансамбль по результатам AutoML.
    
    Args:
        automl_result: результат AutoML поиска
        X: фичи для обучения
        y: метки
        regimes: режимы рынка
    
    Returns:
        обученный AdaptiveEnsemble
    """

    ensemble = AdaptiveEnsemble(
        config=automl_result.best_config,
        use_stacking=True,
    )

    ensemble.fit(X, y, regimes)

    return ensemble


