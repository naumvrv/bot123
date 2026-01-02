"""
AutoML для автоматического поиска оптимальной архитектуры модели.

Использует Optuna для:
- Выбора набора моделей в ансамбле
- Оптимизации гиперпараметров каждой модели
- Оптимизации весов ансамбля
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np
import optuna
from optuna.pruners import MedianPruner
from optuna.samplers import TPESampler
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedKFold

from src.config import get_logger

logger = get_logger(__name__)


@dataclass
class ModelConfig:
    """Конфигурация модели."""

    model_type: str
    params: dict[str, Any] = field(default_factory=dict)
    weight: float = 1.0
    enabled: bool = True


@dataclass
class EnsembleConfig:
    """Конфигурация ансамбля."""

    models: list[ModelConfig] = field(default_factory=list)
    use_stacking: bool = True
    meta_learner_type: str = "logistic"

    def get_enabled_models(self) -> list[ModelConfig]:
        """Получить список активных моделей."""
        return [m for m in self.models if m.enabled]


@dataclass
class AutoMLResult:
    """Результат AutoML поиска."""

    best_config: EnsembleConfig
    best_score: float
    best_trial_number: int
    n_trials: int
    optimization_history: list[float] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Преобразовать в словарь."""
        return {
            "best_score": self.best_score,
            "best_trial_number": self.best_trial_number,
            "n_trials": self.n_trials,
            "models": [
                {
                    "type": m.model_type,
                    "params": m.params,
                    "weight": m.weight,
                }
                for m in self.best_config.get_enabled_models()
            ],
        }


class AutoMLArchitectureSearch:
    """
    Автоматический поиск оптимальной ML-архитектуры.
    
    Использует Optuna для:
    - Выбора комбинации моделей (LightGBM, XGBoost, CatBoost, и др.)
    - Оптимизации гиперпараметров
    - Подбора весов ансамбля
    """

    def __init__(
        self,
        n_trials: int = 100,
        cv_folds: int = 5,
        random_state: int = 42,
        n_jobs: int = -1,
        metric: Literal["f1_macro", "f1_weighted", "accuracy"] = "f1_macro",
        time_budget_seconds: int | None = None,
    ) -> None:
        self.n_trials = n_trials
        self.cv_folds = cv_folds
        self.random_state = random_state
        self.n_jobs = n_jobs
        self.metric = metric
        self.time_budget_seconds = time_budget_seconds

        self._study: optuna.Study | None = None
        self._X_train: np.ndarray | None = None
        self._y_train: np.ndarray | None = None
        self._X_val: np.ndarray | None = None
        self._y_val: np.ndarray | None = None

    def search(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        X_val: np.ndarray | None = None,
        y_val: np.ndarray | None = None,
    ) -> AutoMLResult:
        """
        Выполнить поиск оптимальной архитектуры.
        
        Args:
            X_train: обучающие фичи
            y_train: обучающие метки
            X_val: валидационные фичи (опционально)
            y_val: валидационные метки (опционально)
        
        Returns:
            AutoMLResult с лучшей конфигурацией
        """
        self._X_train = X_train
        self._y_train = y_train
        self._X_val = X_val
        self._y_val = y_val

        logger.info(f"Starting AutoML search with {self.n_trials} trials...")

        # Создаём study
        self._study = optuna.create_study(
            direction="maximize",
            sampler=TPESampler(seed=self.random_state),
            pruner=MedianPruner(n_startup_trials=10, n_warmup_steps=5),
        )

        # Оптимизируем
        self._study.optimize(
            self._objective,
            n_trials=self.n_trials,
            timeout=self.time_budget_seconds,
            n_jobs=min(4, self.n_jobs) if self.n_jobs > 0 else 4,
            show_progress_bar=True,
        )

        # Формируем результат
        best_config = self._trial_to_config(self._study.best_trial)

        result = AutoMLResult(
            best_config=best_config,
            best_score=self._study.best_value,
            best_trial_number=self._study.best_trial.number,
            n_trials=len(self._study.trials),
            optimization_history=[t.value for t in self._study.trials if t.value is not None],
        )

        logger.info(f"AutoML search complete. Best score: {result.best_score:.4f}")
        logger.info(f"Best models: {[m.model_type for m in result.best_config.get_enabled_models()]}")

        return result

    def _objective(self, trial: optuna.Trial) -> float:
        """Целевая функция для оптимизации."""

        # 1. Выбираем модели для ансамбля
        use_lgbm = trial.suggest_categorical("use_lgbm", [True, False])
        use_xgb = trial.suggest_categorical("use_xgb", [True, False])
        use_catboost = trial.suggest_categorical("use_catboost", [True, False])
        use_rf = trial.suggest_categorical("use_rf", [True, False])

        # Минимум одна модель
        if not any([use_lgbm, use_xgb, use_catboost, use_rf]):
            use_lgbm = True

        models = []

        # 2. Гиперпараметры для каждой модели
        if use_lgbm:
            lgbm_params = self._get_lgbm_params(trial)
            models.append(ModelConfig("lightgbm", lgbm_params))

        if use_xgb:
            xgb_params = self._get_xgb_params(trial)
            models.append(ModelConfig("xgboost", xgb_params))

        if use_catboost:
            catboost_params = self._get_catboost_params(trial)
            models.append(ModelConfig("catboost", catboost_params))

        if use_rf:
            rf_params = self._get_rf_params(trial)
            models.append(ModelConfig("random_forest", rf_params))

        # 3. Веса для ансамбля
        if len(models) > 1:
            weights = []
            for i, model in enumerate(models):
                w = trial.suggest_float(f"weight_{model.model_type}", 0.1, 1.0)
                weights.append(w)

            # Нормализуем веса
            total = sum(weights)
            for i, w in enumerate(weights):
                models[i].weight = w / total

        # 4. Оцениваем конфигурацию
        config = EnsembleConfig(models=models)
        score = self._evaluate_config(config)

        return score

    def _get_lgbm_params(self, trial: optuna.Trial) -> dict[str, Any]:
        """Гиперпараметры для LightGBM."""
        return {
            "objective": "multiclass",
            "num_class": 3,
            "boosting_type": "gbdt",
            "num_leaves": trial.suggest_int("lgbm_num_leaves", 20, 100),
            "learning_rate": trial.suggest_float("lgbm_learning_rate", 0.01, 0.2, log=True),
            "n_estimators": trial.suggest_int("lgbm_n_estimators", 100, 500),
            "max_depth": trial.suggest_int("lgbm_max_depth", 3, 12),
            "min_child_samples": trial.suggest_int("lgbm_min_child_samples", 5, 50),
            "subsample": trial.suggest_float("lgbm_subsample", 0.6, 1.0),
            "colsample_bytree": trial.suggest_float("lgbm_colsample_bytree", 0.6, 1.0),
            "reg_alpha": trial.suggest_float("lgbm_reg_alpha", 1e-8, 10.0, log=True),
            "reg_lambda": trial.suggest_float("lgbm_reg_lambda", 1e-8, 10.0, log=True),
            "class_weight": "balanced",
            "random_state": self.random_state,
            "verbose": -1,
            "n_jobs": -1,
        }

    def _get_xgb_params(self, trial: optuna.Trial) -> dict[str, Any]:
        """Гиперпараметры для XGBoost."""
        return {
            "objective": "multi:softprob",
            "num_class": 3,
            "booster": "gbtree",
            "n_estimators": trial.suggest_int("xgb_n_estimators", 100, 500),
            "max_depth": trial.suggest_int("xgb_max_depth", 3, 12),
            "learning_rate": trial.suggest_float("xgb_learning_rate", 0.01, 0.2, log=True),
            "subsample": trial.suggest_float("xgb_subsample", 0.6, 1.0),
            "colsample_bytree": trial.suggest_float("xgb_colsample_bytree", 0.6, 1.0),
            "min_child_weight": trial.suggest_int("xgb_min_child_weight", 1, 10),
            "gamma": trial.suggest_float("xgb_gamma", 1e-8, 1.0, log=True),
            "reg_alpha": trial.suggest_float("xgb_reg_alpha", 1e-8, 10.0, log=True),
            "reg_lambda": trial.suggest_float("xgb_reg_lambda", 1e-8, 10.0, log=True),
            "random_state": self.random_state,
            "n_jobs": -1,
            "verbosity": 0,
        }

    def _get_catboost_params(self, trial: optuna.Trial) -> dict[str, Any]:
        """Гиперпараметры для CatBoost."""
        return {
            "loss_function": "MultiClass",
            "iterations": trial.suggest_int("catboost_iterations", 100, 500),
            "depth": trial.suggest_int("catboost_depth", 3, 10),
            "learning_rate": trial.suggest_float("catboost_learning_rate", 0.01, 0.2, log=True),
            "l2_leaf_reg": trial.suggest_float("catboost_l2_leaf_reg", 1e-8, 10.0, log=True),
            "bagging_temperature": trial.suggest_float("catboost_bagging_temp", 0.0, 1.0),
            "random_strength": trial.suggest_float("catboost_random_strength", 1e-8, 10.0, log=True),
            "auto_class_weights": "Balanced",
            "random_seed": self.random_state,
            "verbose": False,
            "thread_count": -1,
        }

    def _get_rf_params(self, trial: optuna.Trial) -> dict[str, Any]:
        """Гиперпараметры для Random Forest."""
        return {
            "n_estimators": trial.suggest_int("rf_n_estimators", 100, 500),
            "max_depth": trial.suggest_int("rf_max_depth", 5, 30),
            "min_samples_split": trial.suggest_int("rf_min_samples_split", 2, 20),
            "min_samples_leaf": trial.suggest_int("rf_min_samples_leaf", 1, 10),
            "max_features": trial.suggest_categorical("rf_max_features", ["sqrt", "log2", None]),
            "class_weight": "balanced",
            "random_state": self.random_state,
            "n_jobs": -1,
        }

    def _evaluate_config(self, config: EnsembleConfig) -> float:
        """
        Оценить конфигурацию ансамбля.
        
        Использует кросс-валидацию или валидационный набор.
        """

        try:
            import catboost as cb
            import lightgbm as lgb
            import xgboost as xgb
        except ImportError:
            lgb = xgb = cb = None

        enabled_models = config.get_enabled_models()

        if not enabled_models:
            return 0.0

        # Используем CV или отдельный val set
        if self._X_val is not None and self._y_val is not None:
            return self._evaluate_on_validation(config, enabled_models, lgb, xgb, cb)
        else:
            return self._evaluate_with_cv(config, enabled_models, lgb, xgb, cb)

    def _evaluate_on_validation(
        self,
        config: EnsembleConfig,
        enabled_models: list[ModelConfig],
        lgb, xgb, cb,
    ) -> float:
        """Оценка на валидационном наборе."""

        predictions = []
        weights = []

        for model_config in enabled_models:
            model = self._create_model(model_config, lgb, xgb, cb)
            if model is None:
                continue

            try:
                model.fit(self._X_train, self._y_train)

                if hasattr(model, 'predict_proba'):
                    pred = model.predict_proba(self._X_val)
                else:
                    pred = np.eye(3)[model.predict(self._X_val)]

                predictions.append(pred)
                weights.append(model_config.weight)

            except Exception as e:
                logger.warning(f"Model {model_config.model_type} failed: {e}")
                continue

        if not predictions:
            return 0.0

        # Взвешенное усреднение
        weights = np.array(weights) / sum(weights)
        ensemble_pred = sum(w * p for w, p in zip(weights, predictions))
        y_pred = np.argmax(ensemble_pred, axis=1)

        # Рассчитываем метрику
        if self.metric == "f1_macro":
            score = f1_score(self._y_val, y_pred, average='macro')
        elif self.metric == "f1_weighted":
            score = f1_score(self._y_val, y_pred, average='weighted')
        else:
            score = (y_pred == self._y_val).mean()

        return score

    def _evaluate_with_cv(
        self,
        config: EnsembleConfig,
        enabled_models: list[ModelConfig],
        lgb, xgb, cb,
    ) -> float:
        """Оценка через кросс-валидацию."""

        cv = StratifiedKFold(
            n_splits=self.cv_folds,
            shuffle=True,
            random_state=self.random_state,
        )

        scores = []

        for train_idx, val_idx in cv.split(self._X_train, self._y_train):
            X_tr, X_v = self._X_train[train_idx], self._X_train[val_idx]
            y_tr, y_v = self._y_train[train_idx], self._y_train[val_idx]

            predictions = []
            weights = []

            for model_config in enabled_models:
                model = self._create_model(model_config, lgb, xgb, cb)
                if model is None:
                    continue

                try:
                    model.fit(X_tr, y_tr)

                    if hasattr(model, 'predict_proba'):
                        pred = model.predict_proba(X_v)
                    else:
                        pred = np.eye(3)[model.predict(X_v)]

                    predictions.append(pred)
                    weights.append(model_config.weight)

                except Exception:
                    continue

            if not predictions:
                continue

            # Взвешенное усреднение
            weights = np.array(weights) / sum(weights)
            ensemble_pred = sum(w * p for w, p in zip(weights, predictions))
            y_pred = np.argmax(ensemble_pred, axis=1)

            if self.metric == "f1_macro":
                score = f1_score(y_v, y_pred, average='macro')
            elif self.metric == "f1_weighted":
                score = f1_score(y_v, y_pred, average='weighted')
            else:
                score = (y_pred == y_v).mean()

            scores.append(score)

        return np.mean(scores) if scores else 0.0

    def _create_model(self, model_config: ModelConfig, lgb, xgb, cb):
        """Создать экземпляр модели."""
        from sklearn.ensemble import RandomForestClassifier

        if model_config.model_type == "lightgbm":
            if lgb is None:
                return None
            return lgb.LGBMClassifier(**model_config.params)

        elif model_config.model_type == "xgboost":
            if xgb is None:
                return None
            return xgb.XGBClassifier(**model_config.params)

        elif model_config.model_type == "catboost":
            if cb is None:
                return None
            return cb.CatBoostClassifier(**model_config.params)

        elif model_config.model_type == "random_forest":
            return RandomForestClassifier(**model_config.params)

        return None

    def _trial_to_config(self, trial: optuna.Trial) -> EnsembleConfig:
        """Преобразовать trial в конфигурацию ансамбля."""
        models = []

        params = trial.params

        if params.get("use_lgbm", False):
            lgbm_params = {k.replace("lgbm_", ""): v for k, v in params.items() if k.startswith("lgbm_")}
            lgbm_params["objective"] = "multiclass"
            lgbm_params["num_class"] = 3
            lgbm_params["class_weight"] = "balanced"
            lgbm_params["random_state"] = self.random_state
            lgbm_params["verbose"] = -1
            lgbm_params["n_jobs"] = -1

            weight = params.get("weight_lightgbm", 1.0)
            models.append(ModelConfig("lightgbm", lgbm_params, weight))

        if params.get("use_xgb", False):
            xgb_params = {k.replace("xgb_", ""): v for k, v in params.items() if k.startswith("xgb_")}
            xgb_params["objective"] = "multi:softprob"
            xgb_params["num_class"] = 3
            xgb_params["random_state"] = self.random_state
            xgb_params["verbosity"] = 0
            xgb_params["n_jobs"] = -1

            weight = params.get("weight_xgboost", 1.0)
            models.append(ModelConfig("xgboost", xgb_params, weight))

        if params.get("use_catboost", False):
            cat_params = {k.replace("catboost_", ""): v for k, v in params.items() if k.startswith("catboost_")}
            cat_params["loss_function"] = "MultiClass"
            cat_params["auto_class_weights"] = "Balanced"
            cat_params["random_seed"] = self.random_state
            cat_params["verbose"] = False

            weight = params.get("weight_catboost", 1.0)
            models.append(ModelConfig("catboost", cat_params, weight))

        if params.get("use_rf", False):
            rf_params = {k.replace("rf_", ""): v for k, v in params.items() if k.startswith("rf_")}
            rf_params["class_weight"] = "balanced"
            rf_params["random_state"] = self.random_state
            rf_params["n_jobs"] = -1

            weight = params.get("weight_random_forest", 1.0)
            models.append(ModelConfig("random_forest", rf_params, weight))

        # Нормализуем веса
        if models:
            total_weight = sum(m.weight for m in models)
            for m in models:
                m.weight = m.weight / total_weight

        return EnsembleConfig(models=models)


def run_automl(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray | None = None,
    y_val: np.ndarray | None = None,
    n_trials: int = 50,
    metric: str = "f1_macro",
) -> AutoMLResult:
    """
    Удобная функция для запуска AutoML.
    
    Args:
        X_train: обучающие фичи
        y_train: обучающие метки
        X_val: валидационные фичи
        y_val: валидационные метки
        n_trials: количество попыток
        metric: метрика для оптимизации
    
    Returns:
        AutoMLResult
    """
    automl = AutoMLArchitectureSearch(n_trials=n_trials, metric=metric)
    return automl.search(X_train, y_train, X_val, y_val)


