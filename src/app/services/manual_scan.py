"""
Сервис ручного сканирования рынка.

Вынесен из delivery/telegram для соблюдения архитектурного принципа
"Telegram — только delivery".

Refactored to use:
- Constants from config (ERROR-21: no magic numbers)
- Retry wrapper for network operations (ERROR-22)
- OHLCV mapper for data transformation (ERROR-20)
- Contracts for structured results (ERROR-24)
- ML Worker for process isolation (ERROR-58/59/65)
"""
from __future__ import annotations

import asyncio
import time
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
from src.config.constants import (
    SCAN_FETCH_TIMEOUT_S,
    SCAN_FEATURES_TIMEOUT_S,
    SCAN_GENERATE_TIMEOUT_S,
    SCAN_MAX_CONCURRENT_REQUESTS,
    SCAN_RATE_LIMIT_DELAY_S,
)
from src.common.retry import with_retry, is_retryable_error
from src.data.collectors import get_collector, get_ranked_instruments
from src.data.mappers import to_ohlcv_frame
from src.ml.runtime import MLWorkerClient
from src.signals.generator import (
    AsyncSignalGenerator,
    SignalCandidate,
    SignalGenerator,
)
from src.signals.validator import SignalValidator
from src.strategy.ml_engine import FeatureBuilder, MLModel, load_model

# Level Up imports for decision-flow
from src.level_up.integration import ScanPipelineAdapter, ScanWithDecisionFlowResult
from src.level_up.decision_flow.contracts import DecisionStatus

logger = get_logger(__name__)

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
    """
    Сервис ручного сканирования рынка.
    
    Отвечает за:
    - Параллельное сканирование множества инструментов
    - Генерацию сигналов через ML модель (через ML Worker процесс)
    - Валидацию сигналов по заданным критериям
    - Агрегацию результатов и статистики
    
    Изолирован от delivery слоя (Telegram) - принимает параметры,
    возвращает структурированные результаты.
    
    Использует ML Worker (отдельный процесс) для инференса при наличии,
    что обеспечивает изоляцию ресурсов и реальные тайм-ауты (ERROR-58/59/65).
    """

    def __init__(
        self,
        model: MLModel | None = None,
        worker_client: MLWorkerClient | None = None,
    ) -> None:
        """
        Args:
            model: ML модель (если None, попытается загрузить из кэша)
            worker_client: ML Worker client (если None, не используется worker)
        """
        self.model = model or get_model()
        self._worker_client = worker_client
        self._async_generator: AsyncSignalGenerator | None = None
    
    @property
    def use_worker(self) -> bool:
        """Check if ML Worker is available for inference."""
        client = self._worker_client
        return client is not None and client.is_running and not client.is_degraded
    
    def _get_async_generator(self) -> AsyncSignalGenerator | None:
        """Get or create async signal generator."""
        if self._worker_client is None:
            return None
        if self._async_generator is None:
            self._async_generator = AsyncSignalGenerator(self._worker_client)
        return self._async_generator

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
        start_time = time.monotonic()
        
        async with semaphore:
            try:
                # Fetch OHLCV with retry and timeout (ERROR-21, ERROR-22)
                async def fetch_candles():
                    return await asyncio.wait_for(
                        collector.fetch_ohlcv(
                            symbol=symbol,
                            timeframe=timeframe,
                            market_type=market_type,
                            limit=IndicatorConfig.EMA_SLOW + 50,
                        ),
                        timeout=SCAN_FETCH_TIMEOUT_S,
                    )
                
                candles = await with_retry(
                    fetch_candles,
                    operation_name=f"fetch_ohlcv({symbol})",
                )

                if len(candles) < IndicatorConfig.EMA_SLOW + 10:
                    logger.debug(f"{symbol} {timeframe}: insufficient data ({len(candles)} candles)")
                    return ScanResult(
                        symbol=symbol,
                        timeframe=timeframe,
                        signal=None,
                        reason=ScanResultReason.INSUFFICIENT_DATA,
                    )

                # Use centralized OHLCV mapper (ERROR-20)
                df = to_ohlcv_frame(candles)

                # Build features with timeout (ERROR-21)
                features = await asyncio.wait_for(
                    asyncio.to_thread(feature_builder.build_snapshot, df, symbol, timeframe),
                    timeout=SCAN_FEATURES_TIMEOUT_S,
                )
                
                if features is None:
                    logger.debug(f"{symbol} {timeframe}: features is None")
                    return ScanResult(
                        symbol=symbol,
                        timeframe=timeframe,
                        signal=None,
                        reason=ScanResultReason.NO_FEATURES,
                    )

                # Generate signal with timeout (ERROR-21)
                candidate = await asyncio.wait_for(
                    asyncio.to_thread(
                        generator.generate,
                        df=df,
                        features=features,
                        symbol=symbol,
                        exchange=exchange,
                        market_type=market_type,
                        timeframe=timeframe,
                    ),
                    timeout=SCAN_GENERATE_TIMEOUT_S,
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
                    # Return candidate even when validation fails (for lifecycle events)
                    return ScanResult(
                        symbol=symbol,
                        timeframe=timeframe,
                        signal=candidate,  # Include candidate for CANCELLED events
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

            except asyncio.TimeoutError:
                error_msg = f"Timeout scanning {symbol} {timeframe}"
                logger.debug(f"{symbol} {timeframe}: timeout")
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

    async def _scan_single_symbol_async(
        self,
        symbol: str,
        timeframe: str,
        exchange: Exchange,
        market_type: MarketType,
        collector,
        feature_builder: FeatureBuilder,
        async_generator: AsyncSignalGenerator,
        validator: SignalValidator,
        semaphore: asyncio.Semaphore,
    ) -> ScanResult:
        """
        Scan single symbol using ML Worker (async, process-isolated).

        This method uses the ML Worker process for inference, providing:
        - Real timeout enforcement (worker can be killed)
        - Resource isolation (CPU/RAM in separate process)
        - No event loop blocking

        Args:
            symbol: trading pair
            timeframe: timeframe
            exchange: exchange
            market_type: market type
            collector: data collector
            feature_builder: feature builder
            async_generator: async signal generator (uses ML Worker)
            validator: signal validator
            semaphore: semaphore for concurrency limiting

        Returns:
            ScanResult with signal, reason and possible error
        """
        async with semaphore:
            try:
                # Fetch OHLCV with retry and timeout
                async def fetch_candles():
                    return await asyncio.wait_for(
                        collector.fetch_ohlcv(
                            symbol=symbol,
                            timeframe=timeframe,
                            market_type=market_type,
                            limit=IndicatorConfig.EMA_SLOW + 50,
                        ),
                        timeout=SCAN_FETCH_TIMEOUT_S,
                    )

                candles = await with_retry(
                    fetch_candles,
                    operation_name=f"fetch_ohlcv({symbol})",
                )

                if len(candles) < IndicatorConfig.EMA_SLOW + 10:
                    logger.debug(f"{symbol} {timeframe}: insufficient data ({len(candles)} candles)")
                    return ScanResult(
                        symbol=symbol,
                        timeframe=timeframe,
                        signal=None,
                        reason=ScanResultReason.INSUFFICIENT_DATA,
                    )

                # Transform to DataFrame
                df = to_ohlcv_frame(candles)

                # Build features in thread (pandas operations)
                features = await asyncio.wait_for(
                    asyncio.to_thread(feature_builder.build_snapshot, df, symbol, timeframe),
                    timeout=SCAN_FEATURES_TIMEOUT_S,
                )

                if features is None:
                    logger.debug(f"{symbol} {timeframe}: features is None")
                    return ScanResult(
                        symbol=symbol,
                        timeframe=timeframe,
                        signal=None,
                        reason=ScanResultReason.NO_FEATURES,
                    )

                # Generate signal using ML Worker (async, with timeout in worker client)
                result = await async_generator.generate(
                    df=df,
                    features=features,
                    symbol=symbol,
                    exchange=exchange,
                    market_type=market_type,
                    timeframe=timeframe,
                )

                if result.error:
                    logger.debug(f"{symbol} {timeframe}: ML error - {result.error}")
                    return ScanResult(
                        symbol=symbol,
                        timeframe=timeframe,
                        signal=None,
                        reason=ScanResultReason.ERROR,
                        error_msg=result.error,
                    )

                if result.candidate is None:
                    logger.debug(f"{symbol} {timeframe}: no candidate (HOLD or low confidence)")
                    return ScanResult(
                        symbol=symbol,
                        timeframe=timeframe,
                        signal=None,
                        reason=ScanResultReason.NO_CANDIDATE,
                    )

                candidate = result.candidate

                # Validation
                validation = validator.validate(candidate)
                candidate.rejection_reasons = validation.rejection_reasons
                if not validation.is_valid:
                    logger.debug(
                        f"{symbol} {timeframe}: validation failed - {', '.join(validation.rejection_reasons)}"
                    )
                    return ScanResult(
                        symbol=symbol,
                        timeframe=timeframe,
                        signal=candidate,
                        reason=ScanResultReason.VALIDATION_FAILED,
                        rejection_reasons=validation.rejection_reasons,
                    )

                logger.debug(
                    f"{symbol} {timeframe}: ✅ Signal {candidate.direction.value} "
                    f"(conf={candidate.confidence:.0%}, R:R={candidate.risk_reward:.1f}, "
                    f"inference={result.inference_time_ms:.1f}ms)"
                )

                return ScanResult(
                    symbol=symbol,
                    timeframe=timeframe,
                    signal=candidate,
                    reason=ScanResultReason.SUCCESS,
                )

            except asyncio.TimeoutError:
                error_msg = f"Timeout scanning {symbol} {timeframe}"
                logger.debug(f"{symbol} {timeframe}: timeout")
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

        # Check if we should use ML Worker (preferred) or fallback to sync model
        use_worker = self.use_worker
        logger.info(
            f"Scan started: exchange={exchange.value}, market={market_type.value}, "
            f"mode={mode.value}, top_n={top_n}, timeframes={timeframes}, "
            f"use_ml_worker={use_worker}"
        )

        if self.model is None and not use_worker:
            logger.warning("No model loaded and ML Worker not available, returning empty results")
            return summary

        collector = get_collector(exchange)
        feature_builder = FeatureBuilder()
        validator = SignalValidator(
            confidence_threshold=confidence_threshold,
            min_rr=min_rr,
            regime_filter_enabled=regime_filter_enabled,
        )

        # Get generator based on mode
        generator: SignalGenerator | None = None
        async_generator: AsyncSignalGenerator | None = None
        if use_worker:
            async_generator = self._get_async_generator()
        else:
            generator = SignalGenerator(self.model) if self.model else None

        # Получаем инструменты
        logger.debug("Fetching ranked instruments...")
        instruments = await get_ranked_instruments(exchange, market_type, mode, top_n)
        logger.info(f"Got {len(instruments)} instruments, creating {len(instruments) * len(timeframes)} tasks")
        symbols = [i.symbol for i in instruments]
        summary.symbols_count = len(symbols)

        # Инициализируем stats_by_tf
        for tf in timeframes:
            summary.stats_by_tf[tf] = TFStats(timeframe=tf)

        # Создаём семафор для ограничения параллелизма (from constants)
        semaphore = asyncio.Semaphore(SCAN_MAX_CONCURRENT_REQUESTS)

        # Создаём задачи для всех символов и таймфреймов
        tasks = []
        for tf in timeframes:
            for symbol in symbols:
                if use_worker and async_generator:
                    # Use ML Worker (process-isolated, real timeouts)
                    task = self._scan_single_symbol_async(
                        symbol=symbol,
                        timeframe=tf,
                        exchange=exchange,
                        market_type=market_type,
                        collector=collector,
                        feature_builder=feature_builder,
                        async_generator=async_generator,
                        validator=validator,
                        semaphore=semaphore,
                    )
                elif generator:
                    # Fallback to sync model (thread-based, best-effort timeout)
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
                else:
                    continue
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

        # === Level Up: Shadow / Enabled mode ===
        settings = get_settings()
        if settings.level_up_decision_flow_shadow or settings.level_up_decision_flow_enabled:
            await self._run_level_up_parallel(
                summary=summary,
                symbols=symbols,
                timeframes=timeframes,
                exchange=exchange,
                market_type=market_type,
                collector=collector,
                feature_builder=feature_builder,
                async_generator=async_generator,
            )

        return summary

    async def _run_level_up_parallel(
        self,
        summary: ScanSummary,
        symbols: list[str],
        timeframes: list[str],
        exchange: Exchange,
        market_type: MarketType,
        collector,
        feature_builder: FeatureBuilder,
        async_generator: "AsyncSignalGenerator | None",
    ) -> None:
        """
        Параллельный прогон decision-flow (shadow или enabled).
        
        Если shadow — только логируем результаты сравнения.
        Если enabled — (пока только логируем, delivery будет в handlers).
        """
        settings = get_settings()
        mode = "enabled" if settings.level_up_decision_flow_enabled else "shadow"
        
        if async_generator is None:
            logger.debug("Level Up: skipping, no async_generator available")
            return
        
        logger.info(f"Level Up [{mode}]: running decision-flow for {len(symbols)} symbols x {len(timeframes)} TFs")
        
        try:
            start_time = time.time()
            
            adapter = ScanPipelineAdapter(
                collector=collector,
                feature_builder=feature_builder,
                async_generator=async_generator,
            )
            
            # Собираем decision-flow результаты
            level_up_results: list[ScanWithDecisionFlowResult] = []
            
            for tf in timeframes:
                batch_results = await adapter.scan_batch(
                    symbols=symbols,
                    timeframe=tf,
                    exchange=exchange,
                    market_type=market_type,
                    max_concurrency=SCAN_MAX_CONCURRENT_REQUESTS,
                )
                level_up_results.extend(batch_results)
            
            # Измеряем время выполнения
            level_up_time_ms = (time.time() - start_time) * 1000
            
            # Для legacy времени используем примерную оценку (можно улучшить)
            # Если есть timing в summary, используем его, иначе оцениваем
            legacy_time_ms = getattr(summary, "execution_time_ms", 0.0) or 0.0
            
            # Сравнение и логирование
            self._log_level_up_comparison(
                legacy_summary=summary,
                level_up_results=level_up_results,
                mode=mode,
                exchange=exchange,
                market_type=market_type,
                timing_legacy_ms=legacy_time_ms,
                timing_level_up_ms=level_up_time_ms,
            )
        
        except Exception as e:
            logger.error(f"Level Up [{mode}]: error running decision-flow - {e}")
    
    def _log_level_up_comparison(
        self,
        legacy_summary: ScanSummary,
        level_up_results: list[ScanWithDecisionFlowResult],
        mode: str,
        exchange: Exchange,
        market_type: MarketType,
        timing_legacy_ms: float,
        timing_level_up_ms: float,
    ) -> None:
        """
        Логировать сравнение legacy vs decision-flow.
        
        Структурированный лог в формате из docs/shadow_rollout_spec.md.
        """
        from datetime import datetime, UTC
        from src.level_up.decision_flow.contracts import DecisionStatus
        
        # Логируем каждую пару symbol+timeframe отдельно
        for result in level_up_results:
            symbol = result.decision.symbol
            tf = result.decision.timeframe
            
            # Ищем соответствующий legacy сигнал
            legacy_signal: SignalCandidate | None = None
            for sig in legacy_summary.signals:
                if sig.symbol == symbol and sig.timeframe == tf:
                    legacy_signal = sig
                    break
            
            # Формируем legacy данные
            legacy_has_signal = legacy_signal is not None
            legacy_direction = legacy_signal.direction.value if legacy_signal else None
            legacy_confidence = legacy_signal.confidence if legacy_signal else None
            legacy_reason = "success" if legacy_has_signal else "no_candidate"
            
            # Формируем level_up данные
            level_up_status = result.decision.status.value
            level_up_level_blocked = None
            if result.decision.status == DecisionStatus.BLOCK:
                # Определяем уровень блокировки из reasons
                reasons = result.decision.reasons or []
                if any("market_regime" in r.lower() for r in reasons):
                    level_up_level_blocked = "market_regime"
                elif any("whale" in r.lower() for r in reasons):
                    level_up_level_blocked = "whale_context"
                elif any("risk" in r.lower() for r in reasons):
                    level_up_level_blocked = "risk_engine"
                elif any("meta" in r.lower() for r in reasons):
                    level_up_level_blocked = "meta_control"
            
            level_up_has_signal = result.is_allowed and result.has_signal
            level_up_direction = result.decision.signal_direction.value if result.decision.signal_direction else None
            level_up_confidence = result.decision.confidence if result.decision.confidence is not None else None
            level_up_reasons = result.decision.reasons or []
            
            # Определяем mismatch
            mismatch_detected = False
            mismatch_type = None
            mismatch_description = None
            
            if legacy_has_signal and level_up_status == DecisionStatus.BLOCK.value:
                mismatch_detected = True
                mismatch_type = "legacy_signal_level_up_block"
                mismatch_description = f"Legacy gave signal, level_up blocked at {level_up_level_blocked}"
            elif legacy_has_signal and level_up_status == DecisionStatus.HOLD.value:
                mismatch_detected = True
                mismatch_type = "legacy_signal_level_up_hold"
                mismatch_description = "Legacy gave signal, level_up returned HOLD"
            elif not legacy_has_signal and level_up_status == DecisionStatus.ALLOW.value:
                mismatch_detected = True
                mismatch_type = "legacy_none_level_up_allow"
                mismatch_description = "Legacy no signal, level_up allowed"
            elif legacy_direction and level_up_direction and legacy_direction != level_up_direction:
                mismatch_detected = True
                mismatch_type = "direction_mismatch"
                mismatch_description = f"Direction mismatch: legacy={legacy_direction}, level_up={level_up_direction}"
            elif (
                legacy_confidence is not None
                and level_up_confidence is not None
                and abs(legacy_confidence - level_up_confidence) > 0.1
            ):
                mismatch_detected = True
                mismatch_type = "confidence_drift"
                mismatch_description = (
                    f"Confidence drift: legacy={legacy_confidence:.2f}, level_up={level_up_confidence:.2f}"
                )
            
            # Формируем структурированный лог
            log_data = {
                "event": "level_up_shadow_comparison",
                "timestamp": datetime.now(UTC).isoformat(),
                "symbol": symbol,
                "timeframe": tf,
                "exchange": exchange.value,
                "market_type": market_type.value,
                "mode": mode,
                "legacy": {
                    "has_signal": legacy_has_signal,
                    "direction": legacy_direction,
                    "confidence": legacy_confidence,
                    "reason": legacy_reason,
                },
                "level_up": {
                    "status": level_up_status,
                    "level_blocked": level_up_level_blocked,
                    "has_signal": level_up_has_signal,
                    "direction": level_up_direction,
                    "confidence": level_up_confidence,
                    "reasons": level_up_reasons,
                },
                "mismatch": {
                    "detected": mismatch_detected,
                    "type": mismatch_type,
                    "description": mismatch_description,
                },
                "timing": {
                    "legacy_ms": round(timing_legacy_ms, 2),
                    "level_up_ms": round(timing_level_up_ms, 2),
                    "total_ms": round(timing_legacy_ms + timing_level_up_ms, 2),
                },
            }
            
            # Логируем через стандартный логгер с extra для структурированного формата
            logger.info(
                f"Level Up [{mode}] comparison: {symbol} {tf}",
                extra=log_data,
            )
            
            # Дополнительно логируем mismatch'и на уровне DEBUG
            if mismatch_detected:
                logger.debug(
                    f"Level Up [{mode}] MISMATCH: {symbol} {tf} - {mismatch_type}: {mismatch_description}"
                )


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

