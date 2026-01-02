"""
Сервис ручного сканирования рынка.

Вынесен из delivery/telegram для соблюдения архитектурного принципа
"Telegram — только delivery".
"""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

import pandas as pd

from src.config import (
    Exchange,
    IndicatorConfig,
    MarketType,
    SelectionMode,
    SignalDirection,
    get_logger,
    get_settings,
)
from src.data.collectors import get_collector, get_ranked_instruments
from src.signals.generator import SignalCandidate, SignalGenerator
from src.signals.validator import SignalValidator
from src.strategy.ml_engine import FeatureBuilder, MLModel, load_model

logger = get_logger(__name__)

# Константы
MAX_CONCURRENT_REQUESTS = 5  # Максимум параллельных запросов к бирже

# Глобальный кэш модели
_model_cache: MLModel | None = None


class ScanResultReason(str, Enum):
    """Причина результата сканирования одного символа."""

    SUCCESS = "success"
    INSUFFICIENT_DATA = "insufficient_data"
    NO_FEATURES = "no_features"
    NO_CANDIDATE = "no_candidate"  # ML вернул HOLD/NO_TRADE
    VALIDATION_FAILED = "validation_failed"
    ERROR = "error"


@dataclass
class ScanResult:
    """Результат сканирования одного символа."""

    symbol: str
    timeframe: str
    signal: SignalCandidate | None
    reason: ScanResultReason
    error_msg: str | None = None
    rejection_reasons: list[str] | None = None  # Причины отклонения при валидации


@dataclass
class TFStats:
    """Статистика по одному таймфрейму."""

    timeframe: str
    buy: int = 0
    sell: int = 0
    hold: int = 0
    top_signal: SignalCandidate | None = None


@dataclass
class ScanSummary:
    """Полный результат сканирования рынка."""

    signals: list[SignalCandidate] = field(default_factory=list)

    # Общая статистика
    stats_total: dict[str, int] = field(default_factory=lambda: {"buy": 0, "sell": 0, "hold": 0})

    # Статистика по таймфреймам
    stats_by_tf: dict[str, TFStats] = field(default_factory=dict)

    # Debug статистика (почему сигналов нет)
    debug_stats: dict[str, int] = field(default_factory=lambda: {
        "insufficient_data": 0,
        "no_features": 0,
        "no_candidate": 0,
        "validation_failed": 0,
        "errors": 0,
    })

    # Метаданные скана
    symbols_count: int = 0
    tasks_total: int = 0


def get_model() -> MLModel | None:
    """Получить загруженную модель (с кэшированием)."""
    global _model_cache

    if _model_cache is not None:
        return _model_cache

    settings = get_settings()
    model_path = Path(settings.model_path)

    if not model_path.exists():
        return None

    model_files = list(model_path.glob("*.joblib"))
    if not model_files:
        return None

    latest = max(model_files, key=lambda p: p.stat().st_mtime)
    _model_cache = load_model(latest)
    logger.info(f"Loaded model: {latest}")

    return _model_cache


class ManualScanService:
    """Сервис ручного сканирования рынка."""

    def __init__(self, model: MLModel | None = None) -> None:
        """
        Args:
            model: ML модель (если None, попытается загрузить из кэша)
        """
        self.model = model or get_model()

    async def _scan_single_symbol(
        self,
        symbol: str,
        timeframe: str,
        exchange: Exchange,
        market_type: MarketType,
        collector,
        feature_builder: FeatureBuilder,
        generator: SignalGenerator,
        validator: SignalValidator,
        semaphore: asyncio.Semaphore,
    ) -> ScanResult:
        """
        Сканировать один символ на одном таймфрейме.

        Args:
            symbol: торговая пара
            timeframe: таймфрейм
            exchange: биржа
            market_type: тип рынка
            collector: коллектор данных
            feature_builder: билдер фичей
            generator: генератор сигналов
            validator: валидатор сигналов
            semaphore: семафор для ограничения параллелизма

        Returns:
            ScanResult с сигналом, причиной и возможной ошибкой
        """
        async with semaphore:
            try:
                # Таймаут для получения данных с биржи (30 секунд)
                candles = await asyncio.wait_for(
                    collector.fetch_ohlcv(
                        symbol=symbol,
                        timeframe=timeframe,
                        market_type=market_type,
                        limit=IndicatorConfig.EMA_SLOW + 50,
                    ),
                    timeout=30.0,
                )

                if len(candles) < IndicatorConfig.EMA_SLOW + 10:
                    logger.debug(f"{symbol} {timeframe}: insufficient data ({len(candles)} candles)")
                    return ScanResult(
                        symbol=symbol,
                        timeframe=timeframe,
                        signal=None,
                        reason=ScanResultReason.INSUFFICIENT_DATA,
                    )

                df = pd.DataFrame([
                    {
                        "timestamp": c.timestamp,
                        "open": float(c.open),
                        "high": float(c.high),
                        "low": float(c.low),
                        "close": float(c.close),
                        "volume": float(c.volume),
                    }
                    for c in candles
                ])

                features = feature_builder.build_snapshot(df, symbol, timeframe)
                if features is None:
                    logger.debug(f"{symbol} {timeframe}: features is None")
                    return ScanResult(
                        symbol=symbol,
                        timeframe=timeframe,
                        signal=None,
                        reason=ScanResultReason.NO_FEATURES,
                    )

                candidate = generator.generate(
                    df=df,
                    features=features,
                    symbol=symbol,
                    exchange=exchange,
                    market_type=market_type,
                    timeframe=timeframe,
                )

                if candidate is None:
                    logger.debug(f"{symbol} {timeframe}: candidate is None (ML returned HOLD or low confidence)")
                    return ScanResult(
                        symbol=symbol,
                        timeframe=timeframe,
                        signal=None,
                        reason=ScanResultReason.NO_CANDIDATE,
                    )

                # Валидация
                validation = validator.validate(candidate)
                # Сохраняем rejection_reasons в кандидата для отображения в UI
                candidate.rejection_reasons = validation.rejection_reasons
                if not validation.is_valid:
                    logger.debug(
                        f"{symbol} {timeframe}: validation failed - {', '.join(validation.rejection_reasons)}"
                    )
                    return ScanResult(
                        symbol=symbol,
                        timeframe=timeframe,
                        signal=None,
                        reason=ScanResultReason.VALIDATION_FAILED,
                        rejection_reasons=validation.rejection_reasons,
                    )

                logger.debug(
                    f"{symbol} {timeframe}: ✅ Signal {candidate.direction.value} "
                    f"(conf={candidate.confidence:.0%}, R:R={candidate.risk_reward:.1f})"
                )

                return ScanResult(
                    symbol=symbol,
                    timeframe=timeframe,
                    signal=candidate,
                    reason=ScanResultReason.SUCCESS,
                )

            except TimeoutError:
                error_msg = f"Timeout fetching data for {symbol} {timeframe}"
                logger.debug(f"{symbol} {timeframe}: error - {error_msg}")
                return ScanResult(
                    symbol=symbol,
                    timeframe=timeframe,
                    signal=None,
                    reason=ScanResultReason.ERROR,
                    error_msg=error_msg,
                )
            except Exception as e:
                error_msg = str(e)
                logger.error(f"Error scanning {symbol} {timeframe}: {e}")
                return ScanResult(
                    symbol=symbol,
                    timeframe=timeframe,
                    signal=None,
                    reason=ScanResultReason.ERROR,
                    error_msg=error_msg,
                )

    async def scan_market(
        self,
        exchange: Exchange,
        market_type: MarketType,
        mode: SelectionMode,
        timeframes: list[str],
        top_n: int,
        confidence_threshold: float,
        min_rr: float,
        regime_filter_enabled: bool,
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> ScanSummary:
        """
        Выполнить скан рынка (параллельно).

        Args:
            exchange: биржа
            market_type: тип рынка
            mode: режим отбора инструментов
            timeframes: список таймфреймов
            top_n: количество инструментов
            confidence_threshold: порог уверенности
            min_rr: минимальный Risk/Reward
            regime_filter_enabled: включить фильтр режима
            progress_callback: callback для обновления прогресса (current, total)

        Returns:
            ScanSummary с полной статистикой
        """
        summary = ScanSummary()

        logger.info(f"Scan started: exchange={exchange.value}, market={market_type.value}, mode={mode.value}, top_n={top_n}, timeframes={timeframes}")

        if self.model is None:
            logger.warning("No model loaded, returning empty results")
            return summary

        collector = get_collector(exchange)
        feature_builder = FeatureBuilder()
        generator = SignalGenerator(self.model)
        validator = SignalValidator(
            confidence_threshold=confidence_threshold,
            min_rr=min_rr,
            regime_filter_enabled=regime_filter_enabled,
        )

        # Получаем инструменты
        logger.debug("Fetching ranked instruments...")
        instruments = await get_ranked_instruments(exchange, market_type, mode, top_n)
        logger.info(f"Got {len(instruments)} instruments, creating {len(instruments) * len(timeframes)} tasks")
        symbols = [i.symbol for i in instruments]
        summary.symbols_count = len(symbols)

        # Инициализируем stats_by_tf
        for tf in timeframes:
            summary.stats_by_tf[tf] = TFStats(timeframe=tf)

        # Создаём семафор для ограничения параллелизма
        semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)

        # Создаём задачи для всех символов и таймфреймов
        tasks = []
        for tf in timeframes:
            for symbol in symbols:
                task = self._scan_single_symbol(
                    symbol=symbol,
                    timeframe=tf,
                    exchange=exchange,
                    market_type=market_type,
                    collector=collector,
                    feature_builder=feature_builder,
                    generator=generator,
                    validator=validator,
                    semaphore=semaphore,
                )
                tasks.append((tf, task))

        summary.tasks_total = len(tasks)

        # Выполняем с отслеживанием прогресса
        completed = 0

        # Создаём список корутин для asyncio.as_completed
        task_coros = [t[1] for t in tasks]

        for coro in asyncio.as_completed(task_coros):
            result = await coro
            completed += 1

            if progress_callback:
                try:
                    progress_callback(completed, summary.tasks_total)
                except Exception:
                    pass  # Игнорируем ошибки callback

            tf = result.timeframe
            tf_stats = summary.stats_by_tf[tf]

            # Обновляем debug_stats по причинам
            if result.reason == ScanResultReason.INSUFFICIENT_DATA:
                summary.debug_stats["insufficient_data"] += 1
                summary.stats_total["hold"] += 1
                tf_stats.hold += 1
            elif result.reason == ScanResultReason.NO_FEATURES:
                summary.debug_stats["no_features"] += 1
                summary.stats_total["hold"] += 1
                tf_stats.hold += 1
            elif result.reason == ScanResultReason.NO_CANDIDATE:
                summary.debug_stats["no_candidate"] += 1
                summary.stats_total["hold"] += 1
                tf_stats.hold += 1
            elif result.reason == ScanResultReason.VALIDATION_FAILED:
                summary.debug_stats["validation_failed"] += 1
                summary.stats_total["hold"] += 1
                tf_stats.hold += 1
            elif result.reason == ScanResultReason.ERROR:
                summary.debug_stats["errors"] += 1
                summary.stats_total["hold"] += 1
                tf_stats.hold += 1
            elif result.reason == ScanResultReason.SUCCESS and result.signal is not None:
                summary.signals.append(result.signal)

                if result.signal.direction == SignalDirection.BUY:
                    summary.stats_total["buy"] += 1
                    tf_stats.buy += 1
                elif result.signal.direction == SignalDirection.SELL:
                    summary.stats_total["sell"] += 1
                    tf_stats.sell += 1

                # Обновляем top_signal для TF (по confidence)
                if tf_stats.top_signal is None or result.signal.confidence > tf_stats.top_signal.confidence:
                    tf_stats.top_signal = result.signal

        # Логируем статистику для отладки
        logger.info(
            f"Scan completed: {len(summary.signals)} signals found. "
            f"Debug: insufficient_data={summary.debug_stats['insufficient_data']}, "
            f"no_features={summary.debug_stats['no_features']}, "
            f"no_candidate={summary.debug_stats['no_candidate']}, "
            f"validation_failed={summary.debug_stats['validation_failed']}, "
            f"errors={summary.debug_stats['errors']}"
        )

        # Сортируем сигналы по confidence
        summary.signals.sort(key=lambda s: s.confidence, reverse=True)

        return summary


# Функция для обратной совместимости
async def scan_market(
    exchange: Exchange,
    market_type: MarketType,
    mode: SelectionMode,
    timeframes: list[str],
    top_n: int,
    confidence_threshold: float,
    min_rr: float,
    regime_filter_enabled: bool,
    progress_callback: Callable[[int, int], None] | None = None,
) -> tuple[list[SignalCandidate], dict[str, int]]:
    """
    Выполнить скан рынка (обратная совместимость).
    
    Returns:
        (список сигналов, статистика {buy, sell, hold})
    """
    service = ManualScanService()
    summary = await service.scan_market(
        exchange=exchange,
        market_type=market_type,
        mode=mode,
        timeframes=timeframes,
        top_n=top_n,
        confidence_threshold=confidence_threshold,
        min_rr=min_rr,
        regime_filter_enabled=regime_filter_enabled,
        progress_callback=progress_callback,
    )
    return summary.signals, summary.stats_total

