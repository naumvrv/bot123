"""
Логирование решений ML модели для анализа ошибок и оптимизации.

Поддерживает:
- In-memory версию для быстрого доступа во время инференса (DecisionLogger)
- Async версию для интеграции с БД (AsyncDecisionLogger)
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import pandas as pd

from src.analysis.regime_detector import Regime
from src.config import (
    Exchange,
    MarketType,
    RegimeTrend,
    RegimeVolatility,
    SignalDirection,
    TimeframeConfig,
    get_logger,
)

logger = get_logger(__name__)


@dataclass
class DecisionLogEntry:
    """Запись для логирования решения модели."""

    timestamp: datetime
    symbol: str
    timeframe: str
    exchange: Exchange
    market_type: MarketType
    regime: Regime
    predicted_direction: SignalDirection
    confidence: float
    probabilities: dict[str, float]
    entry_price: float
    stop_loss: float
    take_profit: float
    model_version: str
    threshold_used: float
    features_snapshot: dict[str, Any] | None = None


@dataclass
class DecisionRecord:
    """Полная запись решения с исходом."""

    id: int
    timestamp: datetime
    symbol: str
    timeframe: str
    regime_trend: int  # 1=UP, -1=DOWN, 0=RANGE
    regime_volatility: int  # 1=HIGH, -1=LOW, 0=NORMAL
    symbol_group: int
    predicted_direction: str
    confidence: float
    adjusted_confidence: float | None
    threshold_used: float
    probabilities: dict[str, float]
    model_version: str

    # Результат (заполняется позже)
    actual_outcome: str | None = None  # tp, sl, expired
    outcome_pnl: float | None = None
    error_type: str | None = None  # correct, false_positive, neutral


@dataclass
class ErrorAnalysis:
    """Результат анализа ошибок."""

    total_decisions: int
    correct: int
    false_positives: int
    neutrals: int

    accuracy: float
    win_rate: float
    avg_pnl: float

    # Калибровка по бинам confidence
    calibration_by_bin: dict[str, dict[str, float]] = field(default_factory=dict)

    # По режимам
    by_regime: dict[str, dict[str, float]] = field(default_factory=dict)


class DecisionLogger:
    """
    In-memory логгер решений ML модели.
    
    Используется для:
    - Быстрого доступа к статистике во время инференса
    - Расчёта performance по контексту
    - Калибровки confidence
    """

    def __init__(self, max_records: int = 10000) -> None:
        self.max_records = max_records
        self._records: list[DecisionRecord] = []
        self._next_id = 1

        # Индексы для быстрого доступа
        self._by_regime: dict[str, list[int]] = defaultdict(list)  # regime_key -> record indices
        self._by_symbol_group: dict[int, list[int]] = defaultdict(list)
        self._by_timeframe: dict[str, list[int]] = defaultdict(list)

    def log_decision(
        self,
        symbol: str,
        timeframe: str,
        regime_trend: int,
        regime_volatility: int,
        symbol_group: int,
        predicted_direction: SignalDirection,
        confidence: float,
        adjusted_confidence: float | None,
        threshold_used: float,
        probabilities: dict[str, float],
        model_version: str,
    ) -> int:
        """
        Залогировать решение модели.

        Returns:
            ID записи
        """
        record = DecisionRecord(
            id=self._next_id,
            timestamp=datetime.now(UTC),
            symbol=symbol,
            timeframe=timeframe,
            regime_trend=regime_trend,
            regime_volatility=regime_volatility,
            symbol_group=symbol_group,
            predicted_direction=predicted_direction.value,
            confidence=confidence,
            adjusted_confidence=adjusted_confidence,
            threshold_used=threshold_used,
            probabilities=probabilities,
            model_version=model_version,
        )

        self._records.append(record)
        idx = len(self._records) - 1

        # Обновляем индексы
        regime_key = f"{regime_trend}_{regime_volatility}"
        self._by_regime[regime_key].append(idx)
        self._by_symbol_group[symbol_group].append(idx)
        self._by_timeframe[timeframe].append(idx)

        self._next_id += 1

        # Очистка старых записей
        if len(self._records) > self.max_records:
            self._cleanup_old_records()

        return record.id

    def update_outcome(
        self,
        record_id: int,
        actual_outcome: str,
        outcome_pnl: float | None,
        error_type: str,
    ) -> None:
        """Обновить результат решения."""
        for record in self._records:
            if record.id == record_id:
                record.actual_outcome = actual_outcome
                record.outcome_pnl = outcome_pnl
                record.error_type = error_type
                break

    def get_performance_by_context(
        self,
        regime_trend: int | None = None,
        regime_volatility: int | None = None,
        symbol_group: int | None = None,
        timeframe: str | None = None,
        min_samples: int = 30,
    ) -> dict[str, Any]:
        """
        Получить performance статистику для контекста.

        Returns:
            {
                "sample_size": int,
                "win_rate": float,
                "avg_pnl": float,
                "accuracy": float,
            }
        """
        # Фильтруем записи
        filtered = [
            r for r in self._records
            if r.actual_outcome is not None
            and (regime_trend is None or r.regime_trend == regime_trend)
            and (regime_volatility is None or r.regime_volatility == regime_volatility)
            and (symbol_group is None or r.symbol_group == symbol_group)
            and (timeframe is None or r.timeframe == timeframe)
        ]

        sample_size = len(filtered)

        if sample_size == 0:
            return {
                "sample_size": 0,
                "win_rate": 0.5,
                "avg_pnl": 0.0,
                "accuracy": 0.5,
            }

        # Считаем метрики
        wins = sum(1 for r in filtered if r.actual_outcome == "tp")
        correct = sum(1 for r in filtered if r.error_type == "correct")
        pnls = [r.outcome_pnl for r in filtered if r.outcome_pnl is not None]

        win_rate = wins / sample_size if sample_size > 0 else 0.5
        accuracy = correct / sample_size if sample_size > 0 else 0.5
        avg_pnl = sum(pnls) / len(pnls) if pnls else 0.0

        return {
            "sample_size": sample_size,
            "win_rate": win_rate,
            "avg_pnl": avg_pnl,
            "accuracy": accuracy,
        }

    def analyze_errors(self, min_samples: int = 30) -> ErrorAnalysis:
        """
        Анализировать ошибки модели.

        Returns:
            ErrorAnalysis с детальной статистикой
        """
        # Фильтруем завершённые записи
        completed = [r for r in self._records if r.actual_outcome is not None]

        if not completed:
            return ErrorAnalysis(
                total_decisions=0,
                correct=0,
                false_positives=0,
                neutrals=0,
                accuracy=0.5,
                win_rate=0.5,
                avg_pnl=0.0,
            )

        # Базовые метрики
        total = len(completed)
        correct = sum(1 for r in completed if r.error_type == "correct")
        false_positives = sum(1 for r in completed if r.error_type == "false_positive")
        neutrals = sum(1 for r in completed if r.error_type == "neutral")

        wins = sum(1 for r in completed if r.actual_outcome == "tp")
        pnls = [r.outcome_pnl for r in completed if r.outcome_pnl is not None]

        # Калибровка по бинам
        calibration = self._calculate_calibration(completed)

        # По режимам
        by_regime = self._calculate_by_regime(completed)

        return ErrorAnalysis(
            total_decisions=total,
            correct=correct,
            false_positives=false_positives,
            neutrals=neutrals,
            accuracy=correct / total if total > 0 else 0.5,
            win_rate=wins / total if total > 0 else 0.5,
            avg_pnl=sum(pnls) / len(pnls) if pnls else 0.0,
            calibration_by_bin=calibration,
            by_regime=by_regime,
        )

    def _calculate_calibration(
        self,
        records: list[DecisionRecord],
    ) -> dict[str, dict[str, float]]:
        """Рассчитать калибровку по бинам confidence."""
        bins = [
            (0.5, 0.6, "0.5-0.6"),
            (0.6, 0.7, "0.6-0.7"),
            (0.7, 0.8, "0.7-0.8"),
            (0.8, 0.9, "0.8-0.9"),
            (0.9, 1.0, "0.9-1.0"),
        ]

        result = {}
        for low, high, name in bins:
            in_bin = [
                r for r in records
                if low <= r.confidence < high
            ]

            if not in_bin:
                result[name] = {"count": 0, "accuracy": 0.5, "avg_confidence": (low + high) / 2}
                continue

            count = len(in_bin)
            correct = sum(1 for r in in_bin if r.error_type == "correct")
            avg_conf = sum(r.confidence for r in in_bin) / count

            result[name] = {
                "count": count,
                "accuracy": correct / count,
                "avg_confidence": avg_conf,
            }

        return result

    def _calculate_by_regime(
        self,
        records: list[DecisionRecord],
    ) -> dict[str, dict[str, float]]:
        """Рассчитать статистику по режимам."""
        regimes = defaultdict(list)

        for r in records:
            key = f"{r.regime_trend}_{r.regime_volatility}"
            regimes[key].append(r)

        result = {}
        for key, recs in regimes.items():
            count = len(recs)
            wins = sum(1 for r in recs if r.actual_outcome == "tp")
            pnls = [r.outcome_pnl for r in recs if r.outcome_pnl is not None]

            result[key] = {
                "count": count,
                "win_rate": wins / count if count > 0 else 0.5,
                "avg_pnl": sum(pnls) / len(pnls) if pnls else 0.0,
            }

        return result

    def _cleanup_old_records(self) -> None:
        """Удалить старые записи для экономии памяти."""
        # Оставляем последние max_records / 2 записей
        keep = self.max_records // 2
        self._records = self._records[-keep:]

        # Пересоздаём индексы
        self._by_regime.clear()
        self._by_symbol_group.clear()
        self._by_timeframe.clear()

        for idx, record in enumerate(self._records):
            regime_key = f"{record.regime_trend}_{record.regime_volatility}"
            self._by_regime[regime_key].append(idx)
            self._by_symbol_group[record.symbol_group].append(idx)
            self._by_timeframe[record.timeframe].append(idx)


class AsyncDecisionLogger:
    """
    Async версия логгера для работы с БД.
    
    Используется для:
    - Персистентного хранения решений
    - Обновления outcomes после истечения horizon
    - Загрузки исторических данных при старте
    """

    def __init__(self, session: Any) -> None:
        from src.storage.repositories.decision_repo import DecisionRepository

        self.session = session
        self.repo = DecisionRepository(session)

    async def log_decision(self, entry: DecisionLogEntry) -> int:
        """Залогировать решение в БД."""
        from src.storage.models import ModelDecision

        horizon = TimeframeConfig.get_horizon(entry.timeframe)

        decision = ModelDecision(
            timestamp=entry.timestamp,
            symbol=entry.symbol,
            timeframe=entry.timeframe,
            exchange=entry.exchange,
            market_type=entry.market_type,
            regime_trend=entry.regime.trend,
            regime_volatility=entry.regime.volatility,
            predicted_direction=entry.predicted_direction,
            confidence=entry.confidence,
            probabilities=entry.probabilities,
            entry_price=entry.entry_price,
            stop_loss=entry.stop_loss,
            take_profit=entry.take_profit,
            model_version=entry.model_version,
            horizon_candles=horizon,
            threshold_used=entry.threshold_used,
            features_snapshot=entry.features_snapshot,
        )

        created = await self.repo.create(decision)
        logger.debug(
            f"Logged decision to DB: {entry.symbol} {entry.timeframe} "
            f"{entry.predicted_direction.value} conf={entry.confidence:.2%}"
        )
        return created.id

    async def update_outcomes(
        self,
        df_cache: dict[tuple[str, str], pd.DataFrame],
    ) -> int:
        """Обновить результаты ожидающих решений."""
        cutoff = datetime.now(UTC) - timedelta(hours=1)
        pending = await self.repo.get_pending_outcomes(cutoff)

        updated = 0
        for decision in pending:
            key = (decision.symbol, decision.timeframe)
            df = df_cache.get(key)

            if df is None or len(df) == 0:
                continue

            outcome = self._calculate_outcome(decision, df)
            if outcome:
                await self.repo.update_outcome(
                    decision_id=decision.id,
                    actual_outcome=outcome["outcome"],
                    outcome_pnl=outcome["pnl"],
                    outcome_timestamp=outcome["timestamp"],
                    error_type=outcome["error_type"],
                    mfe=outcome.get("mfe"),
                    mae=outcome.get("mae"),
                )
                updated += 1

        if updated > 0:
            logger.info(f"Updated {updated} decision outcomes in DB")

        return updated

    def _calculate_outcome(
        self,
        decision: Any,
        df: pd.DataFrame,
    ) -> dict[str, Any] | None:
        """Рассчитать результат решения на основе данных."""
        if "timestamp" not in df.columns:
            return None

        mask = df["timestamp"] > decision.timestamp
        future_df = df[mask].head(decision.horizon_candles)

        if len(future_df) < decision.horizon_candles:
            return None

        entry = decision.entry_price
        sl = decision.stop_loss
        tp = decision.take_profit
        direction = decision.predicted_direction

        # MFE/MAE
        if direction == SignalDirection.BUY:
            mfe = (future_df["high"].max() - entry) / entry * 100
            mae = (entry - future_df["low"].min()) / entry * 100
        elif direction == SignalDirection.SELL:
            mfe = (entry - future_df["low"].min()) / entry * 100
            mae = (future_df["high"].max() - entry) / entry * 100
        else:
            mfe = mae = 0.0

        outcome, pnl, outcome_ts = self._check_tp_sl_hit(
            future_df, entry, sl, tp, direction
        )

        error_type = self._determine_error_type(direction, outcome)

        return {
            "outcome": outcome,
            "pnl": pnl,
            "timestamp": outcome_ts,
            "error_type": error_type,
            "mfe": mfe,
            "mae": mae,
        }

    def _check_tp_sl_hit(
        self,
        df: pd.DataFrame,
        entry: float,
        sl: float,
        tp: float,
        direction: SignalDirection,
    ) -> tuple[str, float | None, datetime | None]:
        """Проверить достижение TP/SL."""
        for _, row in df.iterrows():
            high = row["high"]
            low = row["low"]
            ts = row.get("timestamp")

            if direction == SignalDirection.BUY:
                if low <= sl:
                    return "sl", (sl - entry) / entry * 100, ts
                if high >= tp:
                    return "tp", (tp - entry) / entry * 100, ts
            elif direction == SignalDirection.SELL:
                if high >= sl:
                    return "sl", (entry - sl) / entry * 100, ts
                if low <= tp:
                    return "tp", (entry - tp) / entry * 100, ts

        return "expired", None, df["timestamp"].iloc[-1] if "timestamp" in df else None

    def _determine_error_type(
        self,
        predicted: SignalDirection,
        outcome: str,
    ) -> str:
        """Определить тип ошибки."""
        if predicted in (SignalDirection.BUY, SignalDirection.SELL):
            if outcome == "tp":
                return "correct"
            elif outcome == "sl":
                return "false_positive"
            return "neutral"
        return "neutral"

    async def get_historical_stats(
        self,
        symbol: str | None = None,
        timeframe: str | None = None,
        regime_trend: RegimeTrend | None = None,
        regime_volatility: RegimeVolatility | None = None,
        days: int = 30,
    ) -> dict[str, Any]:
        """Получить историческую статистику из БД."""
        return await self.repo.get_error_stats(
            symbol=symbol,
            timeframe=timeframe,
            regime_trend=regime_trend,
            regime_volatility=regime_volatility,
            days=days,
        )


# Singleton instance для in-memory логгера
_decision_logger: DecisionLogger | None = None


def get_decision_logger() -> DecisionLogger:
    """Получить singleton in-memory логгера."""
    global _decision_logger
    if _decision_logger is None:
        _decision_logger = DecisionLogger()
    return _decision_logger


def create_decision_log_entry(
    timestamp: datetime,
    symbol: str,
    timeframe: str,
    exchange: Exchange,
    market_type: MarketType,
    regime: Regime,
    predicted_direction: SignalDirection,
    confidence: float,
    probabilities: dict[str, float],
    entry_price: float,
    stop_loss: float,
    take_profit: float,
    model_version: str,
    threshold_used: float,
    features_snapshot: dict[str, Any] | None = None,
) -> DecisionLogEntry:
    """Фабричная функция для создания записи лога."""
    return DecisionLogEntry(
        timestamp=timestamp,
        symbol=symbol,
        timeframe=timeframe,
        exchange=exchange,
        market_type=market_type,
        regime=regime,
        predicted_direction=predicted_direction,
        confidence=confidence,
        probabilities=probabilities,
        entry_price=entry_price,
        stop_loss=stop_loss,
        take_profit=take_profit,
        model_version=model_version,
        threshold_used=threshold_used,
        features_snapshot=features_snapshot,
    )
