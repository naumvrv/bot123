"""
Сервис сканирования watchlist пользователей.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from src.app.services.manual_scan import ManualScanService, ScanResult
from src.config import Exchange, MarketType, get_logger, get_settings
from src.data.collectors import get_collector
from src.signals.generator import SignalCandidate, SignalGenerator
from src.signals.validator import SignalValidator
from src.storage import WatchlistRepository, get_async_session
from src.strategy.ml_engine import FeatureBuilder

# Level Up imports
from src.level_up.integration import ScanPipelineAdapter, ScanWithDecisionFlowResult
from src.level_up.decision_flow.contracts import DecisionStatus

logger = get_logger(__name__)

# Константы
MAX_CONCURRENT_REQUESTS = 3  # Меньше чем для market scan, т.к. watchlist обычно меньше


@dataclass
class WatchlistSignalCache:
    """Кэш последнего сигнала для дедупликации."""
    
    user_id: int
    symbol: str
    timeframe: str
    direction: str
    decision_score: float | None
    timestamp: datetime
    signal_id: int | None = None  # ID сигнала в БД, если был сохранён


class WatchlistSignalDeduplicator:
    """Дедупликатор сигналов для watchlist."""
    
    def __init__(self) -> None:
        # Кэш: (user_id, symbol, timeframe) -> WatchlistSignalCache
        self._cache: dict[tuple[int, str, str], WatchlistSignalCache] = {}
        # Минимальный интервал между сигналами (5 минут)
        self._min_interval = timedelta(minutes=5)
        # Минимальное изменение decision_score для отправки нового сигнала
        self._min_score_delta = 0.05
    
    def should_send(
        self,
        user_id: int,
        signal: SignalCandidate,
        last_signal: WatchlistSignalCache | None = None,
    ) -> bool:
        """
        Проверить, нужно ли отправлять сигнал.
        
        Args:
            user_id: ID пользователя
            signal: новый сигнал
            last_signal: последний отправленный сигнал (из кэша)
            
        Returns:
            True если нужно отправить
        """
        if not last_signal:
            # Первый сигнал - отправляем
            return True
        
        # Проверяем интервал времени
        time_since_last = datetime.now(UTC) - last_signal.timestamp
        if time_since_last < self._min_interval:
            return False
        
        # Проверяем изменение направления
        if signal.direction.value != last_signal.direction:
            return True
        
        # Проверяем значительное изменение decision_score
        if signal.decision_score is not None and last_signal.decision_score is not None:
            score_delta = signal.decision_score - last_signal.decision_score
            if score_delta > self._min_score_delta:
                return True
        
        # Если сигнал был отклонён ранее, но теперь прошёл валидацию
        if signal.rejection_reasons is None or len(signal.rejection_reasons) == 0:
            if last_signal.signal_id is None:  # Последний был отклонён
                return True
        
        return False
    
    def record_sent(
        self,
        user_id: int,
        symbol: str,
        timeframe: str,
        signal: SignalCandidate,
        signal_id: int | None = None,
    ) -> None:
        """
        Записать отправленный сигнал в кэш.
        
        Args:
            user_id: ID пользователя
            symbol: символ
            timeframe: таймфрейм
            signal: отправленный сигнал
            signal_id: ID сигнала в БД (если сохранён)
        """
        key = (user_id, symbol, timeframe)
        self._cache[key] = WatchlistSignalCache(
            user_id=user_id,
            symbol=symbol,
            timeframe=timeframe,
            direction=signal.direction.value,
            decision_score=signal.decision_score,
            timestamp=datetime.now(UTC),
            signal_id=signal_id,
        )
    
    def get_last_signal(
        self,
        user_id: int,
        symbol: str,
        timeframe: str,
    ) -> WatchlistSignalCache | None:
        """Получить последний сигнал из кэша."""
        key = (user_id, symbol, timeframe)
        return self._cache.get(key)
    
    def clear_old_cache(self, max_age_hours: int = 24) -> None:
        """Очистить старый кэш (старше max_age_hours часов)."""
        cutoff = datetime.now(UTC) - timedelta(hours=max_age_hours)
        keys_to_remove = [
            key for key, cache in self._cache.items()
            if cache.timestamp < cutoff
        ]
        for key in keys_to_remove:
            del self._cache[key]
        
        if keys_to_remove:
            logger.debug(f"Cleared {len(keys_to_remove)} old cache entries")


class WatchlistScanService:
    """Сервис сканирования watchlist пользователей."""
    
    def __init__(self, model=None) -> None:
        """
        Args:
            model: ML модель (если None, загрузится из кэша)
        """
        self.scan_service = ManualScanService(model=model)
        self.deduplicator = WatchlistSignalDeduplicator()
    
    async def scan_user_watchlist(
        self,
        user_id: int,
        exchange: Exchange,
        market_type: MarketType,
        confidence_threshold: float,
        min_rr: float,
        regime_filter_enabled: bool,
        timeframes: list[str] | None = None,
    ) -> list[SignalCandidate]:
        """
        Сканировать watchlist одного пользователя.
        
        Args:
            user_id: ID пользователя
            exchange: биржа
            market_type: тип рынка
            confidence_threshold: порог уверенности
            min_rr: минимальный R:R
            regime_filter_enabled: включён ли фильтр режима
            timeframes: список таймфреймов (если None, берётся из watchlist)
            
        Returns:
            Список валидных сигналов
        """
        async with get_async_session() as session:
            watchlist_repo = WatchlistRepository(session)
            watchlist = await watchlist_repo.get_watchlist(user_id)
            # Commit выполняется автоматически в get_async_session()
        
        if not watchlist or not watchlist.is_active:
            return []
        
        if not watchlist.symbols:
            return []
        
        # Используем таймфреймы из watchlist или переданные
        scan_timeframes = timeframes or watchlist.timeframes
        if not scan_timeframes:
            # Если в watchlist нет таймфреймов, используем ["1h"] по умолчанию
            scan_timeframes = ["1h"]
        
        # Создаём компоненты для сканирования
        collector = get_collector(exchange)
        feature_builder = FeatureBuilder()
        generator = SignalGenerator(self.scan_service.model) if self.scan_service.model else None
        validator = SignalValidator(
            confidence_threshold=confidence_threshold,
            min_rr=min_rr,
            regime_filter_enabled=regime_filter_enabled,
        )
        
        if not generator:
            logger.warning(f"No model loaded for user {user_id}")
            return []
        
        # Сканируем все пары и таймфреймы
        signals: list[SignalCandidate] = []
        semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)
        
        tasks = []
        for symbol in watchlist.symbols:
            for timeframe in scan_timeframes:
                task = self.scan_service._scan_single_symbol(
                    symbol=symbol,
                    timeframe=timeframe,
                    exchange=exchange,
                    market_type=market_type,
                    collector=collector,
                    feature_builder=feature_builder,
                    generator=generator,
                    validator=validator,
                    semaphore=semaphore,
                )
                tasks.append((symbol, timeframe, task))
        
        # Выполняем все задачи
        for symbol, timeframe, task in tasks:
            result = await task
            if result.signal:
                # Проверяем дедупликацию
                last_signal = self.deduplicator.get_last_signal(user_id, symbol, timeframe)
                if self.deduplicator.should_send(user_id, result.signal, last_signal):
                    signals.append(result.signal)
        
        # === Level Up: Shadow / Enabled mode ===
        settings = get_settings()
        if settings.level_up_decision_flow_shadow or settings.level_up_decision_flow_enabled:
            await self._run_level_up_watchlist(
                user_id=user_id,
                symbols=watchlist.symbols,
                timeframes=scan_timeframes,
                exchange=exchange,
                market_type=market_type,
                collector=collector,
                feature_builder=feature_builder,
                signals=signals,
            )
        
        return signals

    async def _run_level_up_watchlist(
        self,
        user_id: int,
        symbols: list[str],
        timeframes: list[str],
        exchange: Exchange,
        market_type: MarketType,
        collector,
        feature_builder: FeatureBuilder,
        signals: list[SignalCandidate],
    ) -> None:
        """
        Параллельный прогон decision-flow для watchlist.
        """
        settings = get_settings()
        mode = "enabled" if settings.level_up_decision_flow_enabled else "shadow"
        
        # Нужен async_generator для адаптера
        async_generator = self.scan_service._get_async_generator() if self.scan_service.use_worker else None
        
        if async_generator is None:
            logger.debug(f"Level Up [{mode}]: skipping watchlist scan, no async_generator")
            return
        
        logger.debug(
            f"Level Up [{mode}]: watchlist scan for user {user_id}, "
            f"{len(symbols)} symbols x {len(timeframes)} TFs"
        )
        
        try:
            adapter = ScanPipelineAdapter(
                collector=collector,
                feature_builder=feature_builder,
                async_generator=async_generator,
            )
            
            level_up_results: list[ScanWithDecisionFlowResult] = []
            
            for tf in timeframes:
                batch_results = await adapter.scan_batch(
                    symbols=symbols,
                    timeframe=tf,
                    exchange=exchange,
                    market_type=market_type,
                    max_concurrency=MAX_CONCURRENT_REQUESTS,
                )
                level_up_results.extend(batch_results)
            
            # Логируем сравнение
            level_up_allowed = sum(1 for r in level_up_results if r.is_allowed and r.has_signal)
            level_up_blocked = sum(1 for r in level_up_results if r.decision.status == DecisionStatus.BLOCK)
            level_up_hold = sum(1 for r in level_up_results if r.decision.status == DecisionStatus.HOLD)
            
            logger.info(
                f"Level Up [{mode}] watchlist user={user_id}: "
                f"legacy_signals={len(signals)}, "
                f"level_up: allowed={level_up_allowed}, blocked={level_up_blocked}, hold={level_up_hold}"
            )
        
        except Exception as e:
            logger.error(f"Level Up [{mode}]: watchlist scan error for user {user_id} - {e}")
    
    async def scan_all_active_watchlists(
        self,
        exchange: Exchange | None = None,
        market_type: MarketType | None = None,
        confidence_threshold: float | None = None,
        min_rr: float | None = None,
        regime_filter_enabled: bool | None = None,
    ) -> dict[int, list[SignalCandidate]]:
        """
        Сканировать все активные watchlist.
        
        Args:
            exchange: биржа (если None, используется из настроек пользователя)
            market_type: тип рынка (если None, используется из настроек пользователя)
            confidence_threshold: порог уверенности (если None, используется из настроек пользователя)
            min_rr: минимальный R:R (если None, используется из настроек пользователя)
            regime_filter_enabled: включён ли фильтр режима (если None, используется из настроек пользователя)
            
        Returns:
            Словарь {user_id: [signals]}
        """
        # Получаем все активные watchlist
        async with get_async_session() as session:
            watchlist_repo = WatchlistRepository(session)
            watchlists = await watchlist_repo.get_all_active_watchlists()
            # Commit выполняется автоматически в get_async_session()
        
        # Получаем настройки пользователей для каждого watchlist
        from sqlalchemy import select
        from src.storage.models import User
        results: dict[int, list[SignalCandidate]] = {}
        
        for watchlist in watchlists:
            async with get_async_session() as session:
                # Получаем user по внутреннему ID
                stmt = select(User).where(User.id == watchlist.user_id)
                result = await session.execute(stmt)
                user = result.scalar_one_or_none()
                
                if not user or not user.settings:
                    continue
                
                settings = user.settings
                # Commit выполняется автоматически в get_async_session()
            
            # Используем настройки пользователя или переданные параметры
            signals = await self.scan_user_watchlist(
                user_id=watchlist.user_id,
                exchange=exchange or settings.exchange,
                market_type=market_type or settings.market_type,
                confidence_threshold=confidence_threshold or settings.confidence_threshold,
                min_rr=min_rr or settings.min_rr,
                regime_filter_enabled=regime_filter_enabled if regime_filter_enabled is not None else settings.regime_filter_enabled,
            )
            
            if signals:
                results[watchlist.user_id] = signals
        
        # Очищаем старый кэш
        self.deduplicator.clear_old_cache()
        
        return results

