"""
Метрики качества для бэктеста и ML.

Расширенные метрики:
- Conditional metrics (PnL при confidence > X)
- Stability metrics (performance decay, rolling expectancy)
- Per-regime и per-timeframe разбивка
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    precision_recall_fscore_support,
    roc_auc_score,
)


@dataclass
class ConditionalMetrics:
    """Метрики по условиям (confidence bins, regime, etc)."""

    # PnL при разных уровнях confidence
    pnl_by_confidence_bin: dict[str, dict[str, float]] = field(default_factory=dict)
    # {"0.6-0.7": {"pnl": 0.5, "count": 100, "win_rate": 0.55}}

    # Performance по режимам
    by_regime_trend: dict[str, dict[str, float]] = field(default_factory=dict)
    # {"UP": {"pnl": 0.8, "count": 50, "win_rate": 0.6}}

    by_regime_volatility: dict[str, dict[str, float]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "pnl_by_confidence_bin": self.pnl_by_confidence_bin,
            "by_regime_trend": self.by_regime_trend,
            "by_regime_volatility": self.by_regime_volatility,
        }


@dataclass
class StabilityMetrics:
    """Метрики стабильности модели."""

    # Rolling expectancy (скользящее математическое ожидание)
    rolling_expectancy: list[float] = field(default_factory=list)
    rolling_window: int = 50

    # Performance decay (ухудшение со временем)
    performance_decay_rate: float = 0.0  # % изменения expectancy за период

    # Consistency
    win_streak_max: int = 0
    loss_streak_max: int = 0
    streak_distribution: dict[int, int] = field(default_factory=dict)

    # Volatility of returns
    returns_volatility: float = 0.0
    downside_volatility: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "rolling_expectancy": self.rolling_expectancy,
            "rolling_window": self.rolling_window,
            "performance_decay_rate": self.performance_decay_rate,
            "win_streak_max": self.win_streak_max,
            "loss_streak_max": self.loss_streak_max,
            "streak_distribution": self.streak_distribution,
            "returns_volatility": self.returns_volatility,
            "downside_volatility": self.downside_volatility,
        }


@dataclass
class BacktestMetrics:
    """Метрики бэктеста."""

    # Базовые
    winrate: float
    expectancy: float
    avg_rr: float
    max_drawdown: float

    # Расширенные
    profit_factor: float | None
    sharpe_ratio: float | None
    sortino_ratio: float | None

    # По таймфреймам
    by_timeframe: dict[str, dict[str, float]]

    # По режимам
    by_regime: dict[str, dict[str, float]]

    # Confidence vs outcome
    confidence_bins: dict[str, dict[str, float]]

    # Новые метрики
    conditional: ConditionalMetrics | None = None
    stability: StabilityMetrics | None = None

    def to_dict(self) -> dict[str, Any]:
        result = {
            "winrate": self.winrate,
            "expectancy": self.expectancy,
            "avg_rr": self.avg_rr,
            "max_drawdown": self.max_drawdown,
            "profit_factor": self.profit_factor,
            "sharpe_ratio": self.sharpe_ratio,
            "sortino_ratio": self.sortino_ratio,
            "by_timeframe": self.by_timeframe,
            "by_regime": self.by_regime,
            "confidence_bins": self.confidence_bins,
        }
        if self.conditional:
            result["conditional"] = self.conditional.to_dict()
        if self.stability:
            result["stability"] = self.stability.to_dict()
        return result


@dataclass
class ClassificationMetrics:
    """Метрики классификации для ML."""

    accuracy: float
    precision_buy: float
    recall_buy: float
    f1_buy: float
    precision_sell: float
    recall_sell: float
    f1_sell: float
    roc_auc_ovr: float | None
    confusion: np.ndarray

    # Новые метрики
    precision_hold: float | None = None
    recall_hold: float | None = None
    f1_hold: float | None = None

    # Per-class metrics
    per_class_metrics: dict[str, dict[str, float]] | None = None

    def to_dict(self) -> dict[str, Any]:
        result = {
            "accuracy": self.accuracy,
            "precision_buy": self.precision_buy,
            "recall_buy": self.recall_buy,
            "f1_buy": self.f1_buy,
            "precision_sell": self.precision_sell,
            "recall_sell": self.recall_sell,
            "f1_sell": self.f1_sell,
            "precision_hold": self.precision_hold,
            "recall_hold": self.recall_hold,
            "f1_hold": self.f1_hold,
            "roc_auc_ovr": self.roc_auc_ovr,
            "confusion": self.confusion.tolist(),
        }
        if self.per_class_metrics:
            result["per_class_metrics"] = self.per_class_metrics
        return result


def calculate_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_proba: np.ndarray | None = None,
) -> ClassificationMetrics:
    """
    Рассчитать метрики классификации.

    Args:
        y_true: истинные метки (0, 1, 2)
        y_pred: предсказанные метки
        y_proba: вероятности классов (N x 3)

    Returns:
        ClassificationMetrics
    """
    accuracy = accuracy_score(y_true, y_pred)

    precision, recall, f1, support = precision_recall_fscore_support(
        y_true, y_pred, labels=[0, 1, 2], zero_division=0
    )

    # ROC AUC (one-vs-rest)
    roc_auc = None
    if y_proba is not None:
        try:
            roc_auc = roc_auc_score(y_true, y_proba, multi_class="ovr", average="weighted")
        except ValueError:
            pass

    conf_matrix = confusion_matrix(y_true, y_pred, labels=[0, 1, 2])

    # Per-class metrics
    class_names = ["HOLD", "BUY", "SELL"]
    per_class = {}
    for i, name in enumerate(class_names):
        per_class[name] = {
            "precision": float(precision[i]),
            "recall": float(recall[i]),
            "f1": float(f1[i]),
            "support": int(support[i]) if support is not None else 0,
        }

    return ClassificationMetrics(
        accuracy=accuracy,
        precision_buy=precision[1],  # класс 1 = BUY
        recall_buy=recall[1],
        f1_buy=f1[1],
        precision_sell=precision[2],  # класс 2 = SELL
        recall_sell=recall[2],
        f1_sell=f1[2],
        precision_hold=precision[0],
        recall_hold=recall[0],
        f1_hold=f1[0],
        roc_auc_ovr=roc_auc,
        confusion=conf_matrix,
        per_class_metrics=per_class,
    )


def calculate_trading_metrics(
    pnls: list[float],
    wins: int,
    losses: int,
) -> dict[str, float]:
    """
    Рассчитать торговые метрики.

    Args:
        pnls: список P&L в процентах
        wins: количество выигрышных сделок
        losses: количество проигрышных сделок

    Returns:
        словарь с метриками
    """
    if not pnls:
        return {
            "winrate": 0.0,
            "expectancy": 0.0,
            "profit_factor": 0.0,
            "sharpe_ratio": 0.0,
        }

    pnls_array = np.array(pnls)

    total = wins + losses
    winrate = wins / total if total > 0 else 0.0
    expectancy = np.mean(pnls_array)

    # Profit factor
    gains = pnls_array[pnls_array > 0].sum()
    losses_sum = abs(pnls_array[pnls_array < 0].sum())
    profit_factor = gains / losses_sum if losses_sum > 0 else 0.0

    # Sharpe ratio (упрощённый, без risk-free rate)
    if np.std(pnls_array) > 0:
        sharpe_ratio = np.mean(pnls_array) / np.std(pnls_array) * np.sqrt(252)
    else:
        sharpe_ratio = 0.0

    return {
        "winrate": winrate,
        "expectancy": expectancy,
        "profit_factor": profit_factor,
        "sharpe_ratio": sharpe_ratio,
    }


def calculate_confidence_accuracy(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    confidence: np.ndarray,
    bins: list[float] | None = None,
) -> dict[str, dict[str, float]]:
    """
    Рассчитать accuracy по бинам confidence.

    Args:
        y_true: истинные метки
        y_pred: предсказанные метки
        confidence: confidence scores
        bins: границы бинов

    Returns:
        словарь с accuracy по бинам
    """
    if bins is None:
        bins = [0.5, 0.6, 0.7, 0.8, 0.9, 1.0]

    results = {}

    for i in range(len(bins) - 1):
        low = bins[i]
        high = bins[i + 1]
        bin_name = f"{low:.1f}-{high:.1f}"

        mask = (confidence >= low) & (confidence < high)

        if mask.sum() == 0:
            results[bin_name] = {"count": 0, "accuracy": 0.0}
            continue

        acc = accuracy_score(y_true[mask], y_pred[mask])
        results[bin_name] = {
            "count": int(mask.sum()),
            "accuracy": acc,
        }

    return results


def calculate_conditional_metrics(
    pnls: np.ndarray,
    confidences: np.ndarray,
    regime_trends: np.ndarray | None = None,
    regime_volatilities: np.ndarray | None = None,
    outcomes: np.ndarray | None = None,  # 1 = win, 0 = loss
    bins: list[float] | None = None,
) -> ConditionalMetrics:
    """
    Рассчитать conditional метрики.
    
    Args:
        pnls: массив P&L
        confidences: массив confidence scores
        regime_trends: массив режимов тренда (1=UP, -1=DOWN, 0=RANGE)
        regime_volatilities: массив режимов волатильности
        outcomes: массив исходов (1=win, 0=loss)
        bins: границы бинов confidence
        
    Returns:
        ConditionalMetrics
    """
    if bins is None:
        bins = [0.5, 0.6, 0.7, 0.8, 0.9, 1.0]

    metrics = ConditionalMetrics()

    # PnL по бинам confidence
    for i in range(len(bins) - 1):
        low = bins[i]
        high = bins[i + 1]
        bin_name = f"{low:.1f}-{high:.1f}"

        mask = (confidences >= low) & (confidences < high)

        if mask.sum() == 0:
            metrics.pnl_by_confidence_bin[bin_name] = {
                "pnl": 0.0, "count": 0, "win_rate": 0.0, "avg_confidence": 0.0
            }
            continue

        bin_pnls = pnls[mask]
        bin_wins = np.sum(bin_pnls > 0) if outcomes is None else np.sum(outcomes[mask] == 1)

        metrics.pnl_by_confidence_bin[bin_name] = {
            "pnl": float(np.mean(bin_pnls)),
            "count": int(mask.sum()),
            "win_rate": float(bin_wins / mask.sum()),
            "avg_confidence": float(np.mean(confidences[mask])),
        }

    # По режимам тренда
    if regime_trends is not None:
        regime_map = {1: "UP", -1: "DOWN", 0: "RANGE"}
        for regime_int, regime_name in regime_map.items():
            mask = regime_trends == regime_int
            if mask.sum() == 0:
                continue

            regime_pnls = pnls[mask]
            regime_wins = np.sum(regime_pnls > 0) if outcomes is None else np.sum(outcomes[mask] == 1)

            metrics.by_regime_trend[regime_name] = {
                "pnl": float(np.mean(regime_pnls)),
                "count": int(mask.sum()),
                "win_rate": float(regime_wins / mask.sum()),
            }

    # По режимам волатильности
    if regime_volatilities is not None:
        vol_map = {1: "HIGH", -1: "LOW", 0: "NORMAL"}
        for vol_int, vol_name in vol_map.items():
            mask = regime_volatilities == vol_int
            if mask.sum() == 0:
                continue

            vol_pnls = pnls[mask]
            vol_wins = np.sum(vol_pnls > 0) if outcomes is None else np.sum(outcomes[mask] == 1)

            metrics.by_regime_volatility[vol_name] = {
                "pnl": float(np.mean(vol_pnls)),
                "count": int(mask.sum()),
                "win_rate": float(vol_wins / mask.sum()),
            }

    return metrics


def calculate_stability_metrics(
    pnls: np.ndarray,
    window: int = 50,
) -> StabilityMetrics:
    """
    Рассчитать метрики стабильности.
    
    Args:
        pnls: массив P&L в хронологическом порядке
        window: размер окна для rolling metrics
        
    Returns:
        StabilityMetrics
    """
    metrics = StabilityMetrics(rolling_window=window)

    if len(pnls) < window:
        return metrics

    # Rolling expectancy
    rolling_exp = []
    for i in range(window, len(pnls) + 1):
        window_pnls = pnls[i - window:i]
        rolling_exp.append(float(np.mean(window_pnls)))
    metrics.rolling_expectancy = rolling_exp

    # Performance decay (сравнение первой и последней трети)
    if len(rolling_exp) >= 3:
        third = len(rolling_exp) // 3
        first_third = np.mean(rolling_exp[:third])
        last_third = np.mean(rolling_exp[-third:])

        if first_third != 0:
            metrics.performance_decay_rate = (last_third - first_third) / abs(first_third)
        else:
            metrics.performance_decay_rate = 0.0

    # Streaks
    outcomes = (pnls > 0).astype(int)  # 1 = win, 0 = loss

    current_streak = 0
    current_is_win = None
    win_streaks = []
    loss_streaks = []

    for outcome in outcomes:
        is_win = outcome == 1

        if current_is_win is None:
            current_is_win = is_win
            current_streak = 1
        elif is_win == current_is_win:
            current_streak += 1
        else:
            # Streak ended
            if current_is_win:
                win_streaks.append(current_streak)
            else:
                loss_streaks.append(current_streak)
            current_is_win = is_win
            current_streak = 1

    # Add last streak
    if current_streak > 0:
        if current_is_win:
            win_streaks.append(current_streak)
        else:
            loss_streaks.append(current_streak)

    metrics.win_streak_max = max(win_streaks) if win_streaks else 0
    metrics.loss_streak_max = max(loss_streaks) if loss_streaks else 0

    # Streak distribution
    all_streaks = win_streaks + loss_streaks
    for streak in all_streaks:
        metrics.streak_distribution[streak] = metrics.streak_distribution.get(streak, 0) + 1

    # Volatility
    metrics.returns_volatility = float(np.std(pnls))

    # Downside volatility (only negative returns)
    negative_pnls = pnls[pnls < 0]
    metrics.downside_volatility = float(np.std(negative_pnls)) if len(negative_pnls) > 0 else 0.0

    return metrics


def calculate_extended_trading_metrics(
    pnls: list[float],
    confidences: list[float] | None = None,
    regime_trends: list[int] | None = None,
    regime_volatilities: list[int] | None = None,
) -> dict[str, Any]:
    """
    Рассчитать расширенные торговые метрики.
    
    Args:
        pnls: список P&L
        confidences: список confidence scores
        regime_trends: список режимов тренда
        regime_volatilities: список режимов волатильности
        
    Returns:
        словарь с расширенными метриками
    """
    if not pnls:
        return {
            "basic": calculate_trading_metrics([], 0, 0),
            "conditional": None,
            "stability": None,
        }

    pnls_array = np.array(pnls)
    wins = int(np.sum(pnls_array > 0))
    losses = int(np.sum(pnls_array < 0))

    # Basic metrics
    basic = calculate_trading_metrics(pnls, wins, losses)

    # Conditional metrics
    conditional = None
    if confidences is not None:
        conditional = calculate_conditional_metrics(
            pnls=pnls_array,
            confidences=np.array(confidences),
            regime_trends=np.array(regime_trends) if regime_trends else None,
            regime_volatilities=np.array(regime_volatilities) if regime_volatilities else None,
        )

    # Stability metrics
    stability = calculate_stability_metrics(pnls_array)

    return {
        "basic": basic,
        "conditional": conditional.to_dict() if conditional else None,
        "stability": stability.to_dict(),
    }
