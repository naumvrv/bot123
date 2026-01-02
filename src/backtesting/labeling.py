"""
Лейблинг данных для обучения ML.

Логика по ТЗ:
- SL = entry − ATR * k_sl
- TP = entry + ATR * k_tp
- BUY: TP достигнут раньше SL в окне N свечей
- SELL: SL достигнут раньше TP
- HOLD: ни TP, ни SL

Расширенный лейблинг включает:
- expected_move: % движения до TP/SL
- risk_level: уровень риска на основе ATR percentile
- MFE: Maximum Favorable Excursion
- MAE: Maximum Adverse Excursion
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from typing import Any

import pandas as pd

from src.analysis.indicators.core import calculate_atr, calculate_percentile
from src.config import TimeframeConfig, get_logger, get_settings

logger = get_logger(__name__)


class Label(IntEnum):
    """Метки для ML."""

    HOLD = 0
    BUY = 1
    SELL = 2


@dataclass
class LabelingParams:
    """Параметры лейблинга."""

    k_sl: float
    k_tp: float
    horizon: int  # количество свечей


@dataclass
class ExtendedLabelResult:
    """Результат расширенного лейблинга для одной свечи."""

    label: int  # 0, 1, 2 (HOLD, BUY, SELL)
    expected_move: float  # % ожидаемого движения
    risk_level: float  # 0-1, уровень риска
    mfe: float  # Max Favorable Excursion (%)
    mae: float  # Max Adverse Excursion (%)
    actual_pnl: float | None  # Реальный P&L если сработал TP/SL
    outcome: str  # "tp", "sl", "hold", "expired"


class Labeler:
    """Класс для лейблинга данных."""

    def __init__(
        self,
        k_sl: float | None = None,
        k_tp: float | None = None,
    ) -> None:
        settings = get_settings()
        self.k_sl = k_sl or settings.k_sl
        self.k_tp = k_tp or settings.k_tp

    def label_dataframe(
        self,
        df: pd.DataFrame,
        timeframe: str,
    ) -> pd.DataFrame:
        """
        Добавить лейблы к DataFrame.

        Args:
            df: DataFrame с колонками: open, high, low, close, volume
            timeframe: таймфрейм для определения горизонта

        Returns:
            DataFrame с добавленной колонкой 'label'
        """
        df = df.copy()

        # Получаем горизонт для таймфрейма
        horizon = TimeframeConfig.get_horizon(timeframe)

        # Рассчитываем ATR
        atr = calculate_atr(df["high"], df["low"], df["close"])
        df["atr"] = atr

        # Рассчитываем TP/SL уровни для BUY
        df["tp_buy"] = df["close"] + atr * self.k_tp
        df["sl_buy"] = df["close"] - atr * self.k_sl

        # Рассчитываем TP/SL уровни для SELL
        df["tp_sell"] = df["close"] - atr * self.k_tp
        df["sl_sell"] = df["close"] + atr * self.k_sl

        # Лейблим каждую свечу
        labels = []
        for i in range(len(df)):
            label = self._label_single(df, i, horizon)
            labels.append(label)

        df["label"] = labels

        # Убираем вспомогательные колонки
        df = df.drop(columns=["atr", "tp_buy", "sl_buy", "tp_sell", "sl_sell"])

        return df

    def _label_single(
        self,
        df: pd.DataFrame,
        idx: int,
        horizon: int,
    ) -> int:
        """
        Определить лейбл для одной свечи.

        Args:
            df: DataFrame
            idx: индекс свечи
            horizon: горизонт в свечах

        Returns:
            Label (0, 1, 2)
        """
        # Проверяем, есть ли достаточно данных вперёд
        if idx + horizon >= len(df):
            return Label.HOLD

        entry = df["close"].iloc[idx]
        tp_buy = df["tp_buy"].iloc[idx]
        sl_buy = df["sl_buy"].iloc[idx]
        tp_sell = df["tp_sell"].iloc[idx]
        sl_sell = df["sl_sell"].iloc[idx]

        # Смотрим на следующие N свечей
        future_high = df["high"].iloc[idx + 1 : idx + 1 + horizon]
        future_low = df["low"].iloc[idx + 1 : idx + 1 + horizon]

        # Проверяем BUY сценарий
        buy_result = self._check_buy_outcome(entry, tp_buy, sl_buy, future_high, future_low)

        # Проверяем SELL сценарий
        sell_result = self._check_sell_outcome(entry, tp_sell, sl_sell, future_high, future_low)

        # Определяем итоговый лейбл
        if buy_result == 1 and sell_result != 1:
            return Label.BUY
        elif sell_result == 1 and buy_result != 1:
            return Label.SELL
        else:
            return Label.HOLD

    def _check_buy_outcome(
        self,
        entry: float,
        tp: float,
        sl: float,
        future_high: pd.Series,
        future_low: pd.Series,
    ) -> int:
        """
        Проверить исход BUY позиции.

        Returns:
            1 = TP hit first, -1 = SL hit first, 0 = neither
        """
        tp_hit_idx = None
        sl_hit_idx = None

        for i, (high, low) in enumerate(zip(future_high, future_low)):
            if tp_hit_idx is None and high >= tp:
                tp_hit_idx = i
            if sl_hit_idx is None and low <= sl:
                sl_hit_idx = i

        if tp_hit_idx is not None and sl_hit_idx is not None:
            return 1 if tp_hit_idx <= sl_hit_idx else -1
        elif tp_hit_idx is not None:
            return 1
        elif sl_hit_idx is not None:
            return -1
        else:
            return 0

    def _check_sell_outcome(
        self,
        entry: float,
        tp: float,
        sl: float,
        future_high: pd.Series,
        future_low: pd.Series,
    ) -> int:
        """
        Проверить исход SELL позиции.

        Returns:
            1 = TP hit first, -1 = SL hit first, 0 = neither
        """
        tp_hit_idx = None
        sl_hit_idx = None

        for i, (high, low) in enumerate(zip(future_high, future_low)):
            if tp_hit_idx is None and low <= tp:
                tp_hit_idx = i
            if sl_hit_idx is None and high >= sl:
                sl_hit_idx = i

        if tp_hit_idx is not None and sl_hit_idx is not None:
            return 1 if tp_hit_idx <= sl_hit_idx else -1
        elif tp_hit_idx is not None:
            return 1
        elif sl_hit_idx is not None:
            return -1
        else:
            return 0

    def get_label_stats(self, df: pd.DataFrame) -> dict[str, int]:
        """Получить статистику по лейблам."""
        if "label" not in df.columns:
            return {}

        counts = df["label"].value_counts().to_dict()
        return {
            "hold": counts.get(Label.HOLD, 0),
            "buy": counts.get(Label.BUY, 0),
            "sell": counts.get(Label.SELL, 0),
            "total": len(df),
        }

    def label_dataframe_extended(
        self,
        df: pd.DataFrame,
        timeframe: str,
    ) -> pd.DataFrame:
        """
        Расширенный лейблинг с дополнительными метриками.

        Добавляет колонки:
        - label: классификационная метка (0, 1, 2)
        - expected_move: ожидаемое % движение
        - risk_level: уровень риска [0, 1]
        - mfe: Maximum Favorable Excursion (%)
        - mae: Maximum Adverse Excursion (%)
        - actual_pnl: реальный P&L (%)
        - outcome: исход (tp, sl, hold, expired)

        Args:
            df: DataFrame с OHLCV данными
            timeframe: таймфрейм

        Returns:
            DataFrame с расширенными лейблами
        """
        df = df.copy()
        horizon = TimeframeConfig.get_horizon(timeframe)

        # Рассчитываем ATR и ATR percentile
        atr = calculate_atr(df["high"], df["low"], df["close"])
        atr_percentile = calculate_percentile(atr, window=100)

        df["atr"] = atr
        df["atr_percentile"] = atr_percentile

        # TP/SL уровни
        df["tp_buy"] = df["close"] + atr * self.k_tp
        df["sl_buy"] = df["close"] - atr * self.k_sl
        df["tp_sell"] = df["close"] - atr * self.k_tp
        df["sl_sell"] = df["close"] + atr * self.k_sl

        # Инициализируем колонки результатов
        labels = []
        expected_moves = []
        risk_levels = []
        mfes = []
        maes = []
        actual_pnls = []
        outcomes = []

        for i in range(len(df)):
            result = self._label_single_extended(df, i, horizon)
            labels.append(result.label)
            expected_moves.append(result.expected_move)
            risk_levels.append(result.risk_level)
            mfes.append(result.mfe)
            maes.append(result.mae)
            actual_pnls.append(result.actual_pnl)
            outcomes.append(result.outcome)

        df["label"] = labels
        df["expected_move"] = expected_moves
        df["risk_level"] = risk_levels
        df["mfe"] = mfes
        df["mae"] = maes
        df["actual_pnl"] = actual_pnls
        df["outcome"] = outcomes

        # Убираем временные колонки
        df = df.drop(columns=["atr", "atr_percentile", "tp_buy", "sl_buy", "tp_sell", "sl_sell"])

        return df

    def _label_single_extended(
        self,
        df: pd.DataFrame,
        idx: int,
        horizon: int,
    ) -> ExtendedLabelResult:
        """
        Расширенный лейблинг для одной свечи.

        Returns:
            ExtendedLabelResult с полной информацией
        """
        # Дефолтный результат для края данных
        if idx + horizon >= len(df):
            risk_level = df["atr_percentile"].iloc[idx] / 100 if not pd.isna(df["atr_percentile"].iloc[idx]) else 0.5
            return ExtendedLabelResult(
                label=Label.HOLD,
                expected_move=0.0,
                risk_level=risk_level,
                mfe=0.0,
                mae=0.0,
                actual_pnl=None,
                outcome="hold",
            )

        entry = df["close"].iloc[idx]
        atr_pct = df["atr_percentile"].iloc[idx]

        tp_buy = df["tp_buy"].iloc[idx]
        sl_buy = df["sl_buy"].iloc[idx]
        tp_sell = df["tp_sell"].iloc[idx]
        sl_sell = df["sl_sell"].iloc[idx]

        # Future data
        future = df.iloc[idx + 1 : idx + 1 + horizon]
        future_high = future["high"]
        future_low = future["low"]

        # Рассчитываем MFE/MAE для обоих направлений
        buy_mfe, buy_mae, buy_outcome, buy_pnl = self._calculate_excursions_buy(
            entry, tp_buy, sl_buy, future_high, future_low
        )
        sell_mfe, sell_mae, sell_outcome, sell_pnl = self._calculate_excursions_sell(
            entry, tp_sell, sl_sell, future_high, future_low
        )

        # Определяем лейбл
        buy_result = self._check_buy_outcome(entry, tp_buy, sl_buy, future_high, future_low)
        sell_result = self._check_sell_outcome(entry, tp_sell, sl_sell, future_high, future_low)

        if buy_result == 1 and sell_result != 1:
            label = Label.BUY
            mfe, mae = buy_mfe, buy_mae
            outcome = buy_outcome
            actual_pnl = buy_pnl
            expected_move = (tp_buy - entry) / entry * 100
        elif sell_result == 1 and buy_result != 1:
            label = Label.SELL
            mfe, mae = sell_mfe, sell_mae
            outcome = sell_outcome
            actual_pnl = sell_pnl
            expected_move = (entry - tp_sell) / entry * 100
        else:
            label = Label.HOLD
            # Для HOLD берём среднее MFE/MAE из обоих направлений
            mfe = max(buy_mfe, sell_mfe)
            mae = max(buy_mae, sell_mae)
            outcome = "hold"
            actual_pnl = None
            expected_move = 0.0

        # Risk level на основе ATR percentile
        risk_level = atr_pct / 100 if not pd.isna(atr_pct) else 0.5
        risk_level = max(0.0, min(1.0, risk_level))

        return ExtendedLabelResult(
            label=label,
            expected_move=expected_move,
            risk_level=risk_level,
            mfe=mfe,
            mae=mae,
            actual_pnl=actual_pnl,
            outcome=outcome,
        )

    def _calculate_excursions_buy(
        self,
        entry: float,
        tp: float,
        sl: float,
        future_high: pd.Series,
        future_low: pd.Series,
    ) -> tuple[float, float, str, float | None]:
        """
        Рассчитать MFE/MAE для BUY позиции.

        Returns:
            (mfe, mae, outcome, pnl)
        """
        if len(future_high) == 0:
            return 0.0, 0.0, "hold", None

        # MFE: максимальное благоприятное движение (цена вверх)
        max_high = future_high.max()
        mfe = (max_high - entry) / entry * 100

        # MAE: максимальное неблагоприятное движение (цена вниз)
        min_low = future_low.min()
        mae = (entry - min_low) / entry * 100

        # Проверяем исход
        tp_hit_idx = None
        sl_hit_idx = None

        for i, (high, low) in enumerate(zip(future_high, future_low)):
            if tp_hit_idx is None and high >= tp:
                tp_hit_idx = i
            if sl_hit_idx is None and low <= sl:
                sl_hit_idx = i

        if tp_hit_idx is not None and (sl_hit_idx is None or tp_hit_idx <= sl_hit_idx):
            outcome = "tp"
            pnl = (tp - entry) / entry * 100
        elif sl_hit_idx is not None:
            outcome = "sl"
            pnl = (sl - entry) / entry * 100
        else:
            outcome = "expired"
            pnl = None

        return mfe, mae, outcome, pnl

    def _calculate_excursions_sell(
        self,
        entry: float,
        tp: float,
        sl: float,
        future_high: pd.Series,
        future_low: pd.Series,
    ) -> tuple[float, float, str, float | None]:
        """
        Рассчитать MFE/MAE для SELL позиции.

        Returns:
            (mfe, mae, outcome, pnl)
        """
        if len(future_high) == 0:
            return 0.0, 0.0, "hold", None

        # MFE: максимальное благоприятное движение (цена вниз)
        min_low = future_low.min()
        mfe = (entry - min_low) / entry * 100

        # MAE: максимальное неблагоприятное движение (цена вверх)
        max_high = future_high.max()
        mae = (max_high - entry) / entry * 100

        # Проверяем исход
        tp_hit_idx = None
        sl_hit_idx = None

        for i, (high, low) in enumerate(zip(future_high, future_low)):
            if tp_hit_idx is None and low <= tp:
                tp_hit_idx = i
            if sl_hit_idx is None and high >= sl:
                sl_hit_idx = i

        if tp_hit_idx is not None and (sl_hit_idx is None or tp_hit_idx <= sl_hit_idx):
            outcome = "tp"
            pnl = (entry - tp) / entry * 100
        elif sl_hit_idx is not None:
            outcome = "sl"
            pnl = (entry - sl) / entry * 100
        else:
            outcome = "expired"
            pnl = None

        return mfe, mae, outcome, pnl

    def get_extended_label_stats(self, df: pd.DataFrame) -> dict[str, Any]:
        """
        Получить расширенную статистику по лейблам.

        Returns:
            Статистика включая средние MFE/MAE, expected_move и т.д.
        """
        if "label" not in df.columns:
            return {}

        stats = {
            "total": len(df),
            "by_label": {},
            "overall": {},
        }

        # По лейблам
        for label_val, label_name in [(0, "hold"), (1, "buy"), (2, "sell")]:
            subset = df[df["label"] == label_val]
            if len(subset) == 0:
                continue

            label_stats = {
                "count": len(subset),
                "pct": len(subset) / len(df) * 100,
            }

            if "expected_move" in df.columns:
                label_stats["avg_expected_move"] = subset["expected_move"].mean()

            if "mfe" in df.columns:
                label_stats["avg_mfe"] = subset["mfe"].mean()

            if "mae" in df.columns:
                label_stats["avg_mae"] = subset["mae"].mean()

            if "risk_level" in df.columns:
                label_stats["avg_risk_level"] = subset["risk_level"].mean()

            if "outcome" in df.columns:
                outcome_counts = subset["outcome"].value_counts().to_dict()
                label_stats["outcomes"] = outcome_counts

                if label_name in ("buy", "sell"):
                    wins = outcome_counts.get("tp", 0)
                    losses = outcome_counts.get("sl", 0)
                    total_trades = wins + losses
                    label_stats["win_rate"] = wins / total_trades if total_trades > 0 else 0.0

            stats["by_label"][label_name] = label_stats

        # Overall stats
        if "actual_pnl" in df.columns:
            pnls = df["actual_pnl"].dropna()
            if len(pnls) > 0:
                stats["overall"]["avg_pnl"] = pnls.mean()
                stats["overall"]["total_pnl"] = pnls.sum()

        return stats

