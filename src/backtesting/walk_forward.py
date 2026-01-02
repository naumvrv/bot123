"""
Walk-forward validation для временных рядов.

Расширенный функционал:
- Expanding window (расширяющееся окно обучения)
- Purged cross-validation (с gap для избежания leakage)
- Aggregated metrics across folds
- Production-ready train_with_walk_forward
"""
from __future__ import annotations

from collections.abc import Generator
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from src.config import get_logger

logger = get_logger(__name__)


@dataclass
class WalkForwardFold:
    """Один fold walk-forward валидации."""

    fold_idx: int
    train_start: int
    train_end: int
    val_start: int
    val_end: int
    test_start: int
    test_end: int

    def get_train_indices(self) -> np.ndarray:
        """Получить индексы для обучения."""
        return np.arange(self.train_start, self.train_end)

    def get_val_indices(self) -> np.ndarray:
        """Получить индексы для валидации."""
        return np.arange(self.val_start, self.val_end)

    def get_test_indices(self) -> np.ndarray:
        """Получить индексы для теста."""
        return np.arange(self.test_start, self.test_end)

    def get_train_size(self) -> int:
        return self.train_end - self.train_start

    def get_test_size(self) -> int:
        return self.test_end - self.test_start


@dataclass
class FoldResult:
    """Результат одного фолда walk-forward."""

    fold_idx: int
    train_size: int
    test_size: int

    # Classification metrics
    accuracy: float = 0.0
    precision_buy: float = 0.0
    recall_buy: float = 0.0
    f1_buy: float = 0.0
    precision_sell: float = 0.0
    recall_sell: float = 0.0
    f1_sell: float = 0.0

    # Trading metrics (from backtest on test set)
    winrate: float = 0.0
    net_expectancy: float = 0.0
    profit_factor: float | None = None
    net_profit_factor: float | None = None
    max_drawdown: float = 0.0
    total_trades: int = 0

    # Coverage (% of samples where model made BUY/SELL prediction)
    coverage: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "fold_idx": self.fold_idx,
            "train_size": self.train_size,
            "test_size": self.test_size,
            "accuracy": round(self.accuracy, 4),
            "precision_buy": round(self.precision_buy, 4),
            "recall_buy": round(self.recall_buy, 4),
            "f1_buy": round(self.f1_buy, 4),
            "precision_sell": round(self.precision_sell, 4),
            "recall_sell": round(self.recall_sell, 4),
            "f1_sell": round(self.f1_sell, 4),
            "winrate": round(self.winrate, 4),
            "net_expectancy": round(self.net_expectancy, 4),
            "profit_factor": round(self.profit_factor, 4) if self.profit_factor else None,
            "net_profit_factor": round(self.net_profit_factor, 4) if self.net_profit_factor else None,
            "max_drawdown": round(self.max_drawdown, 4),
            "total_trades": self.total_trades,
            "coverage": round(self.coverage, 4),
        }


@dataclass
class WalkForwardResult:
    """Агрегированный результат walk-forward валидации."""

    n_folds: int
    total_train_samples: int
    total_test_samples: int

    # Aggregated classification metrics (mean across folds)
    mean_accuracy: float = 0.0
    std_accuracy: float = 0.0
    mean_precision_buy: float = 0.0
    mean_recall_buy: float = 0.0
    mean_f1_buy: float = 0.0
    mean_precision_sell: float = 0.0
    mean_recall_sell: float = 0.0
    mean_f1_sell: float = 0.0

    # Aggregated trading metrics
    mean_winrate: float = 0.0
    std_winrate: float = 0.0
    mean_net_expectancy: float = 0.0
    std_net_expectancy: float = 0.0
    mean_profit_factor: float | None = None
    mean_net_profit_factor: float | None = None
    mean_max_drawdown: float = 0.0
    total_trades: int = 0

    # Coverage
    mean_coverage: float = 0.0

    # Stability metrics
    expectancy_stability: float = 0.0  # 1 - (std / |mean|), higher is more stable

    # Per-fold results
    fold_results: list[FoldResult] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "n_folds": self.n_folds,
            "total_train_samples": self.total_train_samples,
            "total_test_samples": self.total_test_samples,
            # Classification
            "mean_accuracy": round(self.mean_accuracy, 4),
            "std_accuracy": round(self.std_accuracy, 4),
            "mean_precision_buy": round(self.mean_precision_buy, 4),
            "mean_recall_buy": round(self.mean_recall_buy, 4),
            "mean_f1_buy": round(self.mean_f1_buy, 4),
            "mean_precision_sell": round(self.mean_precision_sell, 4),
            "mean_recall_sell": round(self.mean_recall_sell, 4),
            "mean_f1_sell": round(self.mean_f1_sell, 4),
            # Trading
            "mean_winrate": round(self.mean_winrate, 4),
            "std_winrate": round(self.std_winrate, 4),
            "mean_net_expectancy": round(self.mean_net_expectancy, 4),
            "std_net_expectancy": round(self.std_net_expectancy, 4),
            "mean_profit_factor": round(self.mean_profit_factor, 4) if self.mean_profit_factor else None,
            "mean_net_profit_factor": round(self.mean_net_profit_factor, 4) if self.mean_net_profit_factor else None,
            "mean_max_drawdown": round(self.mean_max_drawdown, 4),
            "total_trades": self.total_trades,
            "mean_coverage": round(self.mean_coverage, 4),
            "expectancy_stability": round(self.expectancy_stability, 4),
            "fold_results": [fr.to_dict() for fr in self.fold_results],
        }

    def summary(self) -> str:
        """Текстовое резюме результатов."""
        return (
            f"Walk-Forward Results ({self.n_folds} folds)\n"
            f"{'='*50}\n"
            f"Classification:\n"
            f"  Accuracy: {self.mean_accuracy:.1%} ± {self.std_accuracy:.1%}\n"
            f"  Precision BUY/SELL: {self.mean_precision_buy:.1%} / {self.mean_precision_sell:.1%}\n"
            f"  Recall BUY/SELL: {self.mean_recall_buy:.1%} / {self.mean_recall_sell:.1%}\n"
            f"  F1 BUY/SELL: {self.mean_f1_buy:.2f} / {self.mean_f1_sell:.2f}\n"
            f"\nTrading (with costs):\n"
            f"  Win Rate: {self.mean_winrate:.1%} ± {self.std_winrate:.1%}\n"
            f"  Net Expectancy: {self.mean_net_expectancy:.2f}% ± {self.std_net_expectancy:.2f}%\n"
            f"  Net PF: {self.mean_net_profit_factor:.2f if self.mean_net_profit_factor else 'N/A'}\n"
            f"  Max Drawdown: {self.mean_max_drawdown:.2f}%\n"
            f"  Total Trades: {self.total_trades}\n"
            f"  Coverage: {self.mean_coverage:.1%}\n"
            f"\nStability:\n"
            f"  Expectancy Stability: {self.expectancy_stability:.2f} (higher is better)\n"
        )


class WalkForwardSplitter:
    """
    Splitter для walk-forward валидации временных рядов.

    Разбивает данные на последовательные окна:
    - train: 60%
    - validation: 20%
    - test: 20%

    С перекрытием (rolling window) или без.
    """

    def __init__(
        self,
        n_splits: int = 5,
        train_ratio: float = 0.6,
        val_ratio: float = 0.2,
        test_ratio: float = 0.2,
        gap: int = 0,
    ) -> None:
        """
        Args:
            n_splits: количество фолдов
            train_ratio: доля данных для обучения
            val_ratio: доля данных для валидации
            test_ratio: доля данных для теста
            gap: количество точек между train и val/test (для избежания leakage)
        """
        if abs(train_ratio + val_ratio + test_ratio - 1.0) > 0.01:
            raise ValueError("Ratios must sum to 1.0")

        self.n_splits = n_splits
        self.train_ratio = train_ratio
        self.val_ratio = val_ratio
        self.test_ratio = test_ratio
        self.gap = gap

    def split(
        self,
        n_samples: int,
    ) -> Generator[WalkForwardFold, None, None]:
        """
        Разбить данные на фолды.

        Args:
            n_samples: количество точек данных

        Yields:
            WalkForwardFold
        """
        # Размер одного полного окна (train + val + test)
        window_size = n_samples // self.n_splits

        for fold_idx in range(self.n_splits):
            # Начало текущего окна
            start = fold_idx * window_size

            # Размеры частей
            train_size = int(window_size * self.train_ratio)
            val_size = int(window_size * self.val_ratio)
            test_size = window_size - train_size - val_size

            train_start = start
            train_end = train_start + train_size

            val_start = train_end + self.gap
            val_end = val_start + val_size

            test_start = val_end + self.gap
            test_end = min(test_start + test_size, n_samples)

            yield WalkForwardFold(
                fold_idx=fold_idx,
                train_start=train_start,
                train_end=train_end,
                val_start=val_start,
                val_end=val_end,
                test_start=test_start,
                test_end=test_end,
            )

    def split_expanding(
        self,
        n_samples: int,
        initial_train_size: int | None = None,
    ) -> Generator[WalkForwardFold, None, None]:
        """
        Разбить данные с расширяющимся окном обучения.

        Args:
            n_samples: количество точек данных
            initial_train_size: начальный размер train set

        Yields:
            WalkForwardFold
        """
        if initial_train_size is None:
            initial_train_size = n_samples // (self.n_splits + 1)

        step_size = (n_samples - initial_train_size) // self.n_splits

        for fold_idx in range(self.n_splits):
            train_end = initial_train_size + fold_idx * step_size

            val_size = int(step_size * self.val_ratio / (self.val_ratio + self.test_ratio))
            test_size = step_size - val_size

            train_start = 0
            val_start = train_end + self.gap
            val_end = val_start + val_size
            test_start = val_end + self.gap
            test_end = min(test_start + test_size, n_samples)

            yield WalkForwardFold(
                fold_idx=fold_idx,
                train_start=train_start,
                train_end=train_end,
                val_start=val_start,
                val_end=val_end,
                test_start=test_start,
                test_end=test_end,
            )


def time_series_split(
    df: pd.DataFrame,
    train_ratio: float = 0.6,
    val_ratio: float = 0.2,
    test_ratio: float = 0.2,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Простое разбиение временного ряда на train/val/test.

    Args:
        df: DataFrame с данными
        train_ratio: доля train
        val_ratio: доля val
        test_ratio: доля test

    Returns:
        (train_df, val_df, test_df)
    """
    n = len(df)
    train_end = int(n * train_ratio)
    val_end = int(n * (train_ratio + val_ratio))

    train_df = df.iloc[:train_end].copy()
    val_df = df.iloc[train_end:val_end].copy()
    test_df = df.iloc[val_end:].copy()

    return train_df, val_df, test_df


def aggregate_fold_results(fold_results: list[FoldResult]) -> WalkForwardResult:
    """
    Агрегировать результаты фолдов в итоговый результат.
    
    Args:
        fold_results: список результатов фолдов
        
    Returns:
        WalkForwardResult с агрегированными метриками
    """
    if not fold_results:
        return WalkForwardResult(n_folds=0, total_train_samples=0, total_test_samples=0)

    n_folds = len(fold_results)
    total_train = sum(fr.train_size for fr in fold_results)
    total_test = sum(fr.test_size for fr in fold_results)

    # Arrays for aggregation
    accuracies = np.array([fr.accuracy for fr in fold_results])
    winrates = np.array([fr.winrate for fr in fold_results])
    net_expectancies = np.array([fr.net_expectancy for fr in fold_results])
    pfs = [fr.profit_factor for fr in fold_results if fr.profit_factor is not None]
    net_pfs = [fr.net_profit_factor for fr in fold_results if fr.net_profit_factor is not None]
    drawdowns = np.array([fr.max_drawdown for fr in fold_results])
    coverages = np.array([fr.coverage for fr in fold_results])

    # Expectancy stability: 1 - (std / |mean|) if mean != 0
    mean_exp = float(np.mean(net_expectancies))
    std_exp = float(np.std(net_expectancies))
    if abs(mean_exp) > 0.001:
        stability = max(0, 1 - (std_exp / abs(mean_exp)))
    else:
        stability = 0.0 if std_exp > 0.001 else 1.0

    return WalkForwardResult(
        n_folds=n_folds,
        total_train_samples=total_train,
        total_test_samples=total_test,
        # Classification
        mean_accuracy=float(np.mean(accuracies)),
        std_accuracy=float(np.std(accuracies)),
        mean_precision_buy=float(np.mean([fr.precision_buy for fr in fold_results])),
        mean_recall_buy=float(np.mean([fr.recall_buy for fr in fold_results])),
        mean_f1_buy=float(np.mean([fr.f1_buy for fr in fold_results])),
        mean_precision_sell=float(np.mean([fr.precision_sell for fr in fold_results])),
        mean_recall_sell=float(np.mean([fr.recall_sell for fr in fold_results])),
        mean_f1_sell=float(np.mean([fr.f1_sell for fr in fold_results])),
        # Trading
        mean_winrate=float(np.mean(winrates)),
        std_winrate=float(np.std(winrates)),
        mean_net_expectancy=mean_exp,
        std_net_expectancy=std_exp,
        mean_profit_factor=float(np.mean(pfs)) if pfs else None,
        mean_net_profit_factor=float(np.mean(net_pfs)) if net_pfs else None,
        mean_max_drawdown=float(np.mean(drawdowns)),
        total_trades=sum(fr.total_trades for fr in fold_results),
        mean_coverage=float(np.mean(coverages)),
        expectancy_stability=stability,
        fold_results=fold_results,
    )


def train_with_walk_forward(
    X: np.ndarray,
    y: np.ndarray,
    df_ohlcv: pd.DataFrame,
    timeframe: str,
    model_type: str = "lightgbm",
    n_folds: int = 5,
    expanding: bool = True,
    gap: int = 0,
    confidence_threshold: float = 0.52,
    regime_trend: np.ndarray | None = None,
    regime_volatility: np.ndarray | None = None,
    symbol_group: int | None = None,
    exchange: str | None = None,
) -> tuple[Any, WalkForwardResult]:
    """
    Обучить модель с walk-forward валидацией и бэктестом.
    
    Args:
        X: матрица фич
        y: вектор лейблов
        df_ohlcv: DataFrame с OHLCV для бэктеста
        timeframe: таймфрейм
        model_type: тип модели
        n_folds: количество фолдов
        expanding: использовать расширяющееся окно
        gap: gap между train и test для избежания leakage
        confidence_threshold: порог confidence для бэктеста
        regime_trend: массив режимов тренда
        regime_volatility: массив режимов волатильности
        symbol_group: группа символа
        exchange: биржа
        
    Returns:
        (best_model, WalkForwardResult)
    """
    from src.backtesting.backtest import Backtester, CostModel
    from src.backtesting.metrics import calculate_metrics
    from src.strategy.ml_engine.model import MLModel

    splitter = WalkForwardSplitter(n_splits=n_folds, gap=gap)
    n_samples = len(X)

    fold_results: list[FoldResult] = []
    best_model = None
    best_net_expectancy = float("-inf")

    # Choose split method
    if expanding:
        folds = list(splitter.split_expanding(n_samples))
    else:
        folds = list(splitter.split(n_samples))

    logger.info(f"Starting walk-forward validation with {n_folds} folds (expanding={expanding})")

    for fold in folds:
        fold_idx = fold.fold_idx
        logger.info(f"Fold {fold_idx + 1}/{n_folds}: train={fold.get_train_size()}, test={fold.get_test_size()}")

        # Get indices
        train_idx = fold.get_train_indices()
        test_idx = fold.get_test_indices()

        X_train, y_train = X[train_idx], y[train_idx]
        X_test, y_test = X[test_idx], y[test_idx]

        # Train model on this fold
        model = MLModel(model_type=model_type)
        model.train(X_train, y_train)

        # Predictions
        y_pred = model.predict(X_test)
        y_proba = model.predict_proba(X_test)

        # Classification metrics
        cls_metrics = calculate_metrics(y_test, y_pred, y_proba)

        # Coverage (BUY + SELL predictions / total)
        buy_sell_count = np.sum((y_pred == 1) | (y_pred == 2))
        coverage = buy_sell_count / len(y_pred) if len(y_pred) > 0 else 0.0

        # Backtest on test set
        df_test = df_ohlcv.iloc[test_idx].copy().reset_index(drop=True)
        predictions = pd.Series(y_pred)

        # Confidence = max(P(BUY), P(SELL))
        confidence = pd.Series(np.maximum(y_proba[:, 1], y_proba[:, 2]))

        # Regime data for test set
        rt = pd.Series(regime_trend[test_idx]) if regime_trend is not None else None
        rv = pd.Series(regime_volatility[test_idx]) if regime_volatility is not None else None

        backtester = Backtester(cost_model=CostModel.from_settings())
        bt_result = backtester.run(
            df=df_test,
            predictions=predictions,
            timeframe=timeframe,
            confidence=confidence,
            confidence_threshold=confidence_threshold,
            symbol_group=symbol_group,
            exchange=exchange,
            regime_trend=rt,
            regime_volatility=rv,
        )

        # Create fold result
        fold_result = FoldResult(
            fold_idx=fold_idx,
            train_size=len(train_idx),
            test_size=len(test_idx),
            accuracy=cls_metrics.accuracy,
            precision_buy=cls_metrics.precision_buy,
            recall_buy=cls_metrics.recall_buy,
            f1_buy=cls_metrics.f1_buy,
            precision_sell=cls_metrics.precision_sell,
            recall_sell=cls_metrics.recall_sell,
            f1_sell=cls_metrics.f1_sell,
            winrate=bt_result.winrate,
            net_expectancy=bt_result.net_expectancy,
            profit_factor=bt_result.profit_factor,
            net_profit_factor=bt_result.net_profit_factor,
            max_drawdown=bt_result.max_drawdown,
            total_trades=bt_result.total_trades,
            coverage=coverage,
        )
        fold_results.append(fold_result)

        logger.info(
            f"  Fold {fold_idx + 1}: acc={cls_metrics.accuracy:.3f}, "
            f"WR={bt_result.winrate:.1%}, net_exp={bt_result.net_expectancy:.2f}%, "
            f"trades={bt_result.total_trades}"
        )

        # Track best model by net expectancy
        if bt_result.net_expectancy > best_net_expectancy and bt_result.total_trades >= 10:
            best_net_expectancy = bt_result.net_expectancy
            best_model = model

    # Aggregate results
    wf_result = aggregate_fold_results(fold_results)

    logger.info(f"Walk-forward complete. Mean net expectancy: {wf_result.mean_net_expectancy:.2f}%")

    # If no good model found, train on all data
    if best_model is None:
        logger.warning("No fold produced a good model. Training on all data...")
        best_model = MLModel(model_type=model_type)
        best_model.train(X, y)

    return best_model, wf_result

