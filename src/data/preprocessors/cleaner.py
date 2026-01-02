"""
Предобработка, очистка и Quality Assurance данных.

Функции QA:
- Обнаружение пропусков свечей
- Детектирование аномальных спайков
- Проверка консистентности OHLCV
- Оценка качества данных (quality score)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

import numpy as np
import pandas as pd

from src.config import get_logger

logger = get_logger(__name__)


@dataclass
class DataQualityReport:
    """Отчёт о качестве данных."""

    symbol: str
    exchange: str | None = None
    timeframe: str | None = None

    # Количество свечей
    total_candles: int = 0
    expected_candles: int = 0  # Ожидаемое количество за период

    # Пропуски
    missing_candles: int = 0
    missing_pct: float = 0.0
    gap_periods: list[tuple[Any, Any]] = field(default_factory=list)  # [(start, end), ...]

    # Аномалии
    spike_count: int = 0
    spike_indices: list[int] = field(default_factory=list)
    zero_volume_count: int = 0
    zero_volume_pct: float = 0.0

    # OHLC consistency issues
    ohlc_violations: int = 0

    # NaN/Inf
    nan_count: int = 0
    inf_count: int = 0

    # Итоговый score (0-1, где 1 = идеальное качество)
    quality_score: float = 1.0

    # Рекомендация
    is_usable: bool = True
    issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "exchange": self.exchange,
            "timeframe": self.timeframe,
            "total_candles": self.total_candles,
            "expected_candles": self.expected_candles,
            "missing_candles": self.missing_candles,
            "missing_pct": round(self.missing_pct, 4),
            "spike_count": self.spike_count,
            "zero_volume_count": self.zero_volume_count,
            "zero_volume_pct": round(self.zero_volume_pct, 4),
            "ohlc_violations": self.ohlc_violations,
            "nan_count": self.nan_count,
            "inf_count": self.inf_count,
            "quality_score": round(self.quality_score, 4),
            "is_usable": self.is_usable,
            "issues": self.issues,
        }


class DataQualityChecker:
    """Проверка качества данных."""

    def __init__(
        self,
        spike_threshold: float = 5.0,       # ATR множитель для детекции спайков
        max_missing_pct: float = 5.0,       # Максимальный % пропусков
        max_zero_volume_pct: float = 10.0,  # Максимальный % нулевых объёмов
        min_candles: int = 200,             # Минимум свечей для анализа
    ) -> None:
        self.spike_threshold = spike_threshold
        self.max_missing_pct = max_missing_pct
        self.max_zero_volume_pct = max_zero_volume_pct
        self.min_candles = min_candles

    def check(
        self,
        df: pd.DataFrame,
        symbol: str,
        timeframe: str,
        exchange: str | None = None,
    ) -> DataQualityReport:
        """
        Проверить качество данных.
        
        Args:
            df: DataFrame с OHLCV
            symbol: торговая пара
            timeframe: таймфрейм
            exchange: биржа
            
        Returns:
            DataQualityReport
        """
        report = DataQualityReport(
            symbol=symbol,
            exchange=exchange,
            timeframe=timeframe,
            total_candles=len(df),
        )

        if len(df) < 10:
            report.is_usable = False
            report.quality_score = 0.0
            report.issues.append("Insufficient data (<10 candles)")
            return report

        # 1. Проверка пропусков
        self._check_gaps(df, timeframe, report)

        # 2. Проверка спайков
        self._check_spikes(df, report)

        # 3. Проверка zero volume
        self._check_zero_volume(df, report)

        # 4. Проверка OHLC consistency
        self._check_ohlc_consistency(df, report)

        # 5. Проверка NaN/Inf
        self._check_nan_inf(df, report)

        # 6. Рассчитываем quality score
        self._calculate_quality_score(report)

        # 7. Определяем usability
        self._determine_usability(report)

        return report

    def _check_gaps(
        self,
        df: pd.DataFrame,
        timeframe: str,
        report: DataQualityReport,
    ) -> None:
        """Проверить пропуски во временном ряду."""
        if "timestamp" not in df.columns or len(df) < 2:
            return

        from src.config import TIMEFRAME_MINUTES
        minutes = TIMEFRAME_MINUTES.get(timeframe, 60)
        expected_delta = timedelta(minutes=minutes)

        # Сортируем по времени
        df_sorted = df.sort_values("timestamp")
        timestamps = df_sorted["timestamp"]

        # Ожидаемое количество свечей
        if len(timestamps) >= 2:
            time_range = timestamps.iloc[-1] - timestamps.iloc[0]
            report.expected_candles = int(time_range / expected_delta) + 1

        # Находим пропуски
        gaps = []
        missing = 0
        for i in range(1, len(timestamps)):
            delta = timestamps.iloc[i] - timestamps.iloc[i - 1]
            expected_bars = delta / expected_delta
            if expected_bars > 1.5:  # Допускаем небольшую погрешность
                missing_bars = int(expected_bars) - 1
                missing += missing_bars
                gaps.append((timestamps.iloc[i - 1], timestamps.iloc[i]))

        report.missing_candles = missing
        report.gap_periods = gaps[:10]  # Храним топ-10 пропусков
        if report.expected_candles > 0:
            report.missing_pct = (missing / report.expected_candles) * 100

    def _check_spikes(self, df: pd.DataFrame, report: DataQualityReport) -> None:
        """Детектировать аномальные спайки цены."""
        if "close" not in df.columns or len(df) < 20:
            return

        # Рассчитываем returns
        returns = df["close"].pct_change().abs()

        # Рассчитываем rolling std
        rolling_std = returns.rolling(window=20, min_periods=5).std()

        # Spike = return > spike_threshold * rolling_std
        threshold = rolling_std * self.spike_threshold
        spikes = returns > threshold

        report.spike_count = int(spikes.sum())
        report.spike_indices = list(spikes[spikes].index[:20])  # Топ-20 индексов

    def _check_zero_volume(self, df: pd.DataFrame, report: DataQualityReport) -> None:
        """Проверить нулевые объёмы."""
        if "volume" not in df.columns:
            return

        zero_vol = (df["volume"] == 0) | (df["volume"].isna())
        report.zero_volume_count = int(zero_vol.sum())
        if len(df) > 0:
            report.zero_volume_pct = (report.zero_volume_count / len(df)) * 100

    def _check_ohlc_consistency(self, df: pd.DataFrame, report: DataQualityReport) -> None:
        """Проверить консистентность OHLC."""
        violations = 0

        if all(col in df.columns for col in ["open", "high", "low", "close"]):
            # high должен быть >= max(open, close)
            violations += int((df["high"] < df[["open", "close"]].max(axis=1)).sum())
            # low должен быть <= min(open, close)
            violations += int((df["low"] > df[["open", "close"]].min(axis=1)).sum())
            # high >= low
            violations += int((df["high"] < df["low"]).sum())

        report.ohlc_violations = violations

    def _check_nan_inf(self, df: pd.DataFrame, report: DataQualityReport) -> None:
        """Проверить NaN и Inf значения."""
        numeric_cols = df.select_dtypes(include=[np.number]).columns

        nan_count = 0
        inf_count = 0

        for col in numeric_cols:
            nan_count += int(df[col].isna().sum())
            inf_count += int(np.isinf(df[col]).sum())

        report.nan_count = nan_count
        report.inf_count = inf_count

    def _calculate_quality_score(self, report: DataQualityReport) -> None:
        """Рассчитать итоговый quality score."""
        score = 1.0

        # Штраф за пропуски (до -0.3)
        if report.missing_pct > 0:
            score -= min(0.3, report.missing_pct / 100)

        # Штраф за спайки (до -0.2)
        if report.total_candles > 0:
            spike_pct = report.spike_count / report.total_candles
            score -= min(0.2, spike_pct * 2)

        # Штраф за zero volume (до -0.2)
        if report.zero_volume_pct > 0:
            score -= min(0.2, report.zero_volume_pct / 100)

        # Штраф за OHLC violations (до -0.2)
        if report.total_candles > 0:
            violation_pct = report.ohlc_violations / report.total_candles
            score -= min(0.2, violation_pct)

        # Штраф за NaN/Inf (до -0.1)
        total_values = report.total_candles * 5  # 5 OHLCV columns
        if total_values > 0:
            bad_values_pct = (report.nan_count + report.inf_count) / total_values
            score -= min(0.1, bad_values_pct)

        report.quality_score = max(0.0, score)

    def _determine_usability(self, report: DataQualityReport) -> None:
        """Определить пригодность данных для ML/trading."""
        issues = []

        if report.total_candles < self.min_candles:
            issues.append(f"Insufficient candles: {report.total_candles} < {self.min_candles}")

        if report.missing_pct > self.max_missing_pct:
            issues.append(f"Too many gaps: {report.missing_pct:.1f}% > {self.max_missing_pct}%")

        if report.zero_volume_pct > self.max_zero_volume_pct:
            issues.append(f"Too many zero-volume: {report.zero_volume_pct:.1f}% > {self.max_zero_volume_pct}%")

        if report.ohlc_violations > report.total_candles * 0.01:  # > 1%
            issues.append(f"OHLC violations: {report.ohlc_violations}")

        if report.nan_count > 0 or report.inf_count > 0:
            issues.append(f"NaN/Inf values: {report.nan_count + report.inf_count}")

        if report.quality_score < 0.7:
            issues.append(f"Low quality score: {report.quality_score:.2f}")

        report.issues = issues
        report.is_usable = len(issues) == 0 or report.quality_score >= 0.6


class DataCleaner:
    """Очистка и нормализация OHLCV данных."""

    @staticmethod
    def clean(df: pd.DataFrame) -> pd.DataFrame:
        """
        Очистить DataFrame с OHLCV данными.

        Args:
            df: DataFrame с колонками timestamp, open, high, low, close, volume

        Returns:
            очищенный DataFrame
        """
        df = df.copy()

        # Удаляем дубликаты по timestamp
        df = df.drop_duplicates(subset=["timestamp"], keep="last")

        # Сортируем по времени
        df = df.sort_values("timestamp").reset_index(drop=True)

        # Заполняем NaN в OHLC (forward fill)
        for col in ["open", "high", "low", "close"]:
            if col in df.columns:
                df[col] = df[col].ffill()

        # NaN в volume заменяем на 0
        if "volume" in df.columns:
            df["volume"] = df["volume"].fillna(0)

        # Проверяем консистентность OHLC
        df = DataCleaner._fix_ohlc_consistency(df)

        return df

    @staticmethod
    def _fix_ohlc_consistency(df: pd.DataFrame) -> pd.DataFrame:
        """Исправить несогласованность OHLC (high >= low, etc)."""
        # high должен быть >= max(open, close)
        df["high"] = df[["high", "open", "close"]].max(axis=1)

        # low должен быть <= min(open, close)
        df["low"] = df[["low", "open", "close"]].min(axis=1)

        return df

    @staticmethod
    def resample(
        df: pd.DataFrame,
        from_tf: str,
        to_tf: str,
    ) -> pd.DataFrame:
        """
        Ресемплировать данные в другой таймфрейм.

        Args:
            df: исходный DataFrame
            from_tf: исходный таймфрейм
            to_tf: целевой таймфрейм

        Returns:
            ресемплированный DataFrame
        """
        if "timestamp" not in df.columns:
            raise ValueError("DataFrame must have 'timestamp' column")

        df = df.copy()
        df = df.set_index("timestamp")

        # Маппинг таймфреймов в pandas offset
        tf_map = {
            "1m": "1min",
            "5m": "5min",
            "15m": "15min",
            "1h": "1h",
            "4h": "4h",
            "1d": "1D",
        }

        target_offset = tf_map.get(to_tf)
        if not target_offset:
            raise ValueError(f"Unsupported timeframe: {to_tf}")

        # Агрегация
        resampled = df.resample(target_offset).agg({
            "open": "first",
            "high": "max",
            "low": "min",
            "close": "last",
            "volume": "sum",
        }).dropna()

        resampled = resampled.reset_index()
        return resampled

    @staticmethod
    def fill_gaps(
        df: pd.DataFrame,
        timeframe: str,
    ) -> pd.DataFrame:
        """
        Заполнить пропуски во временном ряду.

        Args:
            df: DataFrame с OHLCV
            timeframe: таймфрейм

        Returns:
            DataFrame без пропусков
        """
        if df.empty:
            return df

        # Маппинг таймфреймов в timedelta
        from datetime import timedelta

        from src.config import TIMEFRAME_MINUTES

        minutes = TIMEFRAME_MINUTES.get(timeframe, 60)
        freq = timedelta(minutes=minutes)

        df = df.copy()
        df = df.set_index("timestamp")

        # Создаём полный индекс
        full_index = pd.date_range(
            start=df.index.min(),
            end=df.index.max(),
            freq=freq,
        )

        # Реиндексируем
        df = df.reindex(full_index)

        # Заполняем пропуски
        df["close"] = df["close"].ffill()
        df["open"] = df["open"].fillna(df["close"])
        df["high"] = df["high"].fillna(df["close"])
        df["low"] = df["low"].fillna(df["close"])
        df["volume"] = df["volume"].fillna(0)

        df = df.reset_index().rename(columns={"index": "timestamp"})
        return df


def clean_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    """Удобная функция для очистки OHLCV."""
    return DataCleaner.clean(df)


def check_data_quality(
    df: pd.DataFrame,
    symbol: str,
    timeframe: str,
    exchange: str | None = None,
) -> DataQualityReport:
    """
    Проверить качество данных.
    
    Args:
        df: DataFrame с OHLCV
        symbol: торговая пара
        timeframe: таймфрейм
        exchange: биржа
        
    Returns:
        DataQualityReport
    """
    checker = DataQualityChecker()
    return checker.check(df, symbol, timeframe, exchange)


def clean_with_qa(
    df: pd.DataFrame,
    symbol: str,
    timeframe: str,
    exchange: str | None = None,
    remove_spikes: bool = True,
    spike_threshold: float = 5.0,
) -> tuple[pd.DataFrame, DataQualityReport]:
    """
    Очистить данные с QA отчётом.
    
    Args:
        df: DataFrame с OHLCV
        symbol: торговая пара
        timeframe: таймфрейм
        exchange: биржа
        remove_spikes: удалять ли аномальные спайки
        spike_threshold: порог для детекции спайков
        
    Returns:
        (cleaned_df, quality_report)
    """
    # Сначала проверяем качество
    checker = DataQualityChecker(spike_threshold=spike_threshold)
    report = checker.check(df, symbol, timeframe, exchange)

    # Очищаем данные
    cleaned = DataCleaner.clean(df)

    # Опционально удаляем спайки
    if remove_spikes and report.spike_indices:
        # Заменяем спайки на интерполированные значения
        for idx in report.spike_indices:
            if 0 < idx < len(cleaned) - 1:
                # Линейная интерполяция
                for col in ["open", "high", "low", "close"]:
                    if col in cleaned.columns:
                        prev_val = cleaned[col].iloc[idx - 1]
                        next_val = cleaned[col].iloc[idx + 1]
                        cleaned.loc[cleaned.index[idx], col] = (prev_val + next_val) / 2

        logger.info(f"{symbol}: Removed {len(report.spike_indices)} spike candles")

    # Заполняем пропуски
    cleaned = DataCleaner.fill_gaps(cleaned, timeframe)

    # Обновляем отчёт после очистки
    report_after = checker.check(cleaned, symbol, timeframe, exchange)

    # Логируем результат
    if not report.is_usable:
        logger.warning(
            f"{symbol} ({exchange}): Data quality issues - "
            f"score={report.quality_score:.2f}, issues={report.issues}"
        )
    else:
        logger.debug(
            f"{symbol} ({exchange}): Quality OK - "
            f"score={report.quality_score:.2f}, candles={report.total_candles}"
        )

    return cleaned, report_after


class MultiExchangeDataNormalizer:
    """
    Нормализация данных с разных бирж.
    
    Обрабатывает различия:
    - Форматы символов (BTC/USDT vs BTCUSDT)
    - Наличие/отсутствие OI, funding rate
    - Разные временные зоны
    - Разные правила округления
    """

    # Стандартные имена колонок
    STANDARD_COLUMNS = ["timestamp", "open", "high", "low", "close", "volume"]

    def __init__(self) -> None:
        # Mapping символов по биржам
        self._symbol_mappings: dict[str, dict[str, str]] = {}

    def normalize(
        self,
        df: pd.DataFrame,
        exchange: str,
        symbol: str,
    ) -> pd.DataFrame:
        """
        Нормализовать DataFrame к стандартному формату.
        
        Args:
            df: исходный DataFrame
            exchange: биржа
            symbol: торговая пара
            
        Returns:
            нормализованный DataFrame
        """
        df = df.copy()

        # 1. Стандартизируем имена колонок
        df = self._standardize_columns(df)

        # 2. Конвертируем типы
        df = self._convert_types(df)

        # 3. Нормализуем timestamp к UTC
        df = self._normalize_timestamps(df)

        # 4. Добавляем метаданные
        df["_exchange"] = exchange
        df["_symbol"] = symbol

        return df

    def _standardize_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """Стандартизировать имена колонок."""
        column_mapping = {
            # Возможные вариации
            "time": "timestamp",
            "datetime": "timestamp",
            "date": "timestamp",
            "o": "open",
            "h": "high",
            "l": "low",
            "c": "close",
            "v": "volume",
            "vol": "volume",
            "qty": "volume",
            "oi": "open_interest",
            "openInterest": "open_interest",
            "fundingRate": "funding_rate",
        }

        df.columns = df.columns.str.lower()
        df = df.rename(columns=column_mapping)

        return df

    def _convert_types(self, df: pd.DataFrame) -> pd.DataFrame:
        """Конвертировать типы данных."""
        # Числовые колонки
        numeric_cols = ["open", "high", "low", "close", "volume"]
        for col in numeric_cols:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")

        # Timestamp
        if "timestamp" in df.columns and not pd.api.types.is_datetime64_any_dtype(df["timestamp"]):
            # Пробуем разные форматы
            try:
                # Milliseconds
                if df["timestamp"].dtype in [np.int64, np.float64] and df["timestamp"].iloc[0] > 1e12:
                    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
                # Seconds
                elif df["timestamp"].dtype in [np.int64, np.float64]:
                    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="s", utc=True)
                else:
                    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
            except Exception:
                logger.warning("Failed to parse timestamps")

        return df

    def _normalize_timestamps(self, df: pd.DataFrame) -> pd.DataFrame:
        """Нормализовать timestamps к UTC (naive)."""
        if "timestamp" in df.columns:
            # Убираем timezone info для совместимости с БД
            if df["timestamp"].dt.tz is not None:
                df["timestamp"] = df["timestamp"].dt.tz_localize(None)

        return df

    def handle_missing_features(
        self,
        df: pd.DataFrame,
        exchange: str,
        required_features: list[str] | None = None,
    ) -> tuple[pd.DataFrame, list[str]]:
        """
        Обработать отсутствующие фичи для биржи.
        
        Args:
            df: DataFrame
            exchange: биржа
            required_features: обязательные фичи
            
        Returns:
            (df с заполненными фичами, список недоступных фич)
        """
        if required_features is None:
            required_features = ["open_interest", "funding_rate"]

        missing = []
        df = df.copy()

        for feature in required_features:
            if feature not in df.columns or df[feature].isna().all():
                # Фича недоступна для этой биржи
                df[feature] = 0.0
                missing.append(feature)
                logger.debug(f"{exchange}: Feature '{feature}' not available, using default 0.0")

        return df, missing

    def get_exchange_capabilities(self, exchange: str) -> dict[str, bool]:
        """
        Получить информацию о доступных данных на бирже.
        
        Returns:
            {"has_funding": bool, "has_oi": bool, ...}
        """
        # Известные возможности бирж
        capabilities = {
            "binance": {
                "has_funding": True,
                "has_oi": True,
                "has_orderbook": True,
                "has_trades": True,
            },
            "bybit": {
                "has_funding": True,
                "has_oi": True,
                "has_orderbook": True,
                "has_trades": True,
            },
            "okx": {
                "has_funding": True,
                "has_oi": True,
                "has_orderbook": True,
                "has_trades": True,
            },
        }

        return capabilities.get(exchange.lower(), {
            "has_funding": False,
            "has_oi": False,
            "has_orderbook": True,
            "has_trades": True,
        })

