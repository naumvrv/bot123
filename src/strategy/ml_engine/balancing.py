"""
Интеллектуальная балансировка классов для ML обучения.

Решает проблему дисбаланса классов (BUY/SELL/HOLD),
которая приводит к низкому recall для миноритарных классов.
"""
from __future__ import annotations

from typing import Literal

import numpy as np
from sklearn.model_selection import StratifiedKFold

from src.config import get_logger

logger = get_logger(__name__)

# Опциональные зависимости для балансировки
try:
    from imblearn.combine import SMOTEENN, SMOTETomek
    from imblearn.over_sampling import ADASYN, SMOTE, RandomOverSampler
    from imblearn.under_sampling import RandomUnderSampler
    IMBALANCED_LEARN_AVAILABLE = True
except ImportError:
    IMBALANCED_LEARN_AVAILABLE = False
    logger.warning(
        "imbalanced-learn not installed. "
        "Install with: pip install imbalanced-learn"
    )


BalancingStrategy = Literal[
    "smote",
    "adasyn",
    "smote_tomek",
    "smote_enn",
    "random_over",
    "random_under",
    "class_weight",
    "adaptive",
]


class DataBalancer:
    """
    Интеллектуальная балансировка классов.
    
    Поддерживает несколько стратегий:
    - smote: Synthetic Minority Over-sampling Technique
    - adasyn: Adaptive Synthetic Sampling
    - smote_tomek: SMOTE + Tomek links удаление
    - smote_enn: SMOTE + Edited Nearest Neighbors
    - random_over: Random oversampling
    - random_under: Random undersampling
    - class_weight: Возвращает веса классов (не изменяет данные)
    - adaptive: Автоматический выбор лучшей стратегии
    """

    def __init__(
        self,
        strategy: BalancingStrategy = "adaptive",
        random_state: int = 42,
    ) -> None:
        self.strategy = strategy
        self.random_state = random_state
        self._selected_strategy: str | None = None

    @property
    def selected_strategy(self) -> str | None:
        """Возвращает выбранную стратегию (для adaptive mode)."""
        return self._selected_strategy

    def balance(
        self,
        X: np.ndarray,
        y: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray]:
        """
        Балансирует классы в данных.
        
        Args:
            X: фичи (N x features)
            y: метки (N,)
        
        Returns:
            (X_balanced, y_balanced)
        """
        if not IMBALANCED_LEARN_AVAILABLE:
            logger.warning("imbalanced-learn not available, returning original data")
            return X, y

        original_dist = dict(zip(*np.unique(y, return_counts=True)))
        logger.info(f"Original class distribution: {original_dist}")

        if self.strategy == "adaptive":
            X_balanced, y_balanced = self._adaptive_balance(X, y)
        else:
            sampler = self._get_sampler(self.strategy)
            if sampler is None:
                return X, y
            X_balanced, y_balanced = sampler.fit_resample(X, y)
            self._selected_strategy = self.strategy

        new_dist = dict(zip(*np.unique(y_balanced, return_counts=True)))
        logger.info(f"Balanced class distribution: {new_dist}")
        logger.info(f"Selected strategy: {self._selected_strategy}")

        return X_balanced, y_balanced

    def _get_sampler(self, strategy: str):
        """Получить sampler по имени стратегии."""
        if strategy == "smote":
            return SMOTE(
                random_state=self.random_state,
                k_neighbors=5,
            )
        elif strategy == "adasyn":
            return ADASYN(
                random_state=self.random_state,
                n_neighbors=5,
            )
        elif strategy == "smote_tomek":
            return SMOTETomek(
                random_state=self.random_state,
            )
        elif strategy == "smote_enn":
            return SMOTEENN(
                random_state=self.random_state,
            )
        elif strategy == "random_over":
            return RandomOverSampler(
                random_state=self.random_state,
            )
        elif strategy == "random_under":
            return RandomUnderSampler(
                random_state=self.random_state,
            )
        else:
            logger.warning(f"Unknown strategy: {strategy}")
            return None

    def _adaptive_balance(
        self,
        X: np.ndarray,
        y: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray]:
        """
        Автоматически выбирает лучшую стратегию балансировки.
        
        Использует кросс-валидацию для оценки качества каждой стратегии.
        """
        from sklearn.linear_model import LogisticRegression
        from sklearn.metrics import f1_score

        strategies = ["smote", "adasyn", "smote_tomek", "random_over"]
        best_strategy = "smote"
        best_score = 0.0

        # Небольшая выборка для быстрой оценки
        sample_size = min(5000, len(X))
        indices = np.random.RandomState(self.random_state).choice(
            len(X), sample_size, replace=False
        )
        X_sample = X[indices]
        y_sample = y[indices]

        for strategy in strategies:
            try:
                sampler = self._get_sampler(strategy)
                if sampler is None:
                    continue

                # Балансируем
                X_bal, y_bal = sampler.fit_resample(X_sample, y_sample)

                # Оцениваем на кросс-валидации
                cv = StratifiedKFold(n_splits=3, shuffle=True, random_state=self.random_state)
                scores = []

                for train_idx, val_idx in cv.split(X_bal, y_bal):
                    clf = LogisticRegression(
                        max_iter=500,
                        class_weight='balanced',
                        random_state=self.random_state,
                    )
                    clf.fit(X_bal[train_idx], y_bal[train_idx])
                    y_pred = clf.predict(X_bal[val_idx])

                    # F1 macro для всех классов
                    score = f1_score(y_bal[val_idx], y_pred, average='macro')
                    scores.append(score)

                avg_score = np.mean(scores)
                logger.debug(f"Strategy {strategy}: F1={avg_score:.4f}")

                if avg_score > best_score:
                    best_score = avg_score
                    best_strategy = strategy

            except Exception as e:
                logger.warning(f"Strategy {strategy} failed: {e}")
                continue

        logger.info(f"Best strategy: {best_strategy} with F1={best_score:.4f}")
        self._selected_strategy = best_strategy

        # Применяем лучшую стратегию к полным данным
        sampler = self._get_sampler(best_strategy)
        return sampler.fit_resample(X, y)

    def get_class_weights(self, y: np.ndarray) -> dict[int, float]:
        """
        Рассчитать веса классов для использования в модели.
        
        Альтернатива oversampling - использовать веса при обучении.
        
        Args:
            y: метки классов
        
        Returns:
            словарь {class_label: weight}
        """
        classes, counts = np.unique(y, return_counts=True)
        total = len(y)
        n_classes = len(classes)

        # Balanced weights: n_samples / (n_classes * n_samples_class)
        weights = {}
        for cls, count in zip(classes, counts):
            weights[int(cls)] = total / (n_classes * count)

        logger.info(f"Class weights: {weights}")
        return weights

    def get_sample_weights(self, y: np.ndarray) -> np.ndarray:
        """
        Получить веса для каждого сэмпла.
        
        Args:
            y: метки классов
        
        Returns:
            массив весов для каждого сэмпла
        """
        class_weights = self.get_class_weights(y)
        sample_weights = np.array([class_weights[int(label)] for label in y])
        return sample_weights


def balance_dataset(
    X: np.ndarray,
    y: np.ndarray,
    strategy: BalancingStrategy = "adaptive",
    random_state: int = 42,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Удобная функция для балансировки датасета.
    
    Args:
        X: фичи
        y: метки
        strategy: стратегия балансировки
        random_state: random seed
    
    Returns:
        (X_balanced, y_balanced)
    """
    balancer = DataBalancer(strategy=strategy, random_state=random_state)
    return balancer.balance(X, y)


def get_class_weights(y: np.ndarray) -> dict[int, float]:
    """
    Рассчитать веса классов.
    
    Args:
        y: метки классов
    
    Returns:
        словарь весов
    """
    balancer = DataBalancer()
    return balancer.get_class_weights(y)


