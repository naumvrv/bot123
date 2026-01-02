"""
Отбор инструментов по режиму (Liquidity/Volatility).
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from src.config import (
    MIN_DAILY_VOLUME_USD,
    STABLE_COIN_BASES,
    Exchange,
    LiquidityConfig,
    MarketType,
    SelectionMode,
    VolatilityConfig,
    get_logger,
)
from src.data.collectors.base import BaseCollector
from src.data.collectors.factory import get_collector

logger = get_logger(__name__)


@dataclass
class RankedInstrument:
    """Ранжированный инструмент."""

    symbol: str
    score: float
    volume_24h: Decimal | None
    open_interest: Decimal | None
    spread_pct: float | None
    atr_percentile: float | None
    price_change_pct: float | None


class InstrumentSelector:
    """Сервис отбора инструментов."""

    def __init__(self, collector: BaseCollector) -> None:
        self.collector = collector

    async def select_instruments(
        self,
        market_type: MarketType,
        mode: SelectionMode,
        top_n: int | None = None,
    ) -> list[RankedInstrument]:
        """
        Отобрать инструменты по заданному режиму.

        Args:
            market_type: тип рынка
            mode: режим отбора
            top_n: количество инструментов

        Returns:
            отсортированный список инструментов
        """
        if mode == SelectionMode.LIQUIDITY:
            return await self._select_by_liquidity(market_type, top_n)
        elif mode == SelectionMode.VOLATILITY:
            return await self._select_by_volatility(market_type, top_n)
        else:
            # Auto: комбинация
            return await self._select_auto(market_type, top_n)

    async def _select_by_liquidity(
        self,
        market_type: MarketType,
        top_n: int | None = None,
    ) -> list[RankedInstrument]:
        """Отбор по ликвидности."""
        top_n = top_n or LiquidityConfig.TOP_N_DEFAULT

        # Получаем все тикеры
        tickers = await self.collector.fetch_tickers(None, market_type)

        if not tickers:
            logger.warning("No tickers fetched for liquidity selection")
            return []

        # Фильтруем активные USDT пары
        # Поддерживаем оба формата: /USDT (spot) и /USDT:USDT (swap/perpetual для OKX)
        tickers = [
            t for t in tickers 
            if (t.symbol.endswith("/USDT") or t.symbol.endswith("/USDT:USDT") or ":USDT" in t.symbol) 
            and t.volume_24h
        ]

        # Исключаем стейблы и низковолатильные пары
        filtered_tickers = []
        for t in tickers:
            # Извлекаем базовый актив (для OKX swap формат: BTC/USDT:USDT -> BTC)
            symbol_parts = t.symbol.split("/")[0]
            base = symbol_parts.split(":")[0].upper()
            # Пропускаем стейблкоины
            if base in STABLE_COIN_BASES:
                continue
            # Пропускаем пары с малым объёмом
            if t.volume_24h and float(t.volume_24h) < MIN_DAILY_VOLUME_USD:
                continue
            filtered_tickers.append(t)

        tickers = filtered_tickers

        # Нормализуем метрики
        max_volume = max((float(t.volume_24h) for t in tickers if t.volume_24h), default=1)

        ranked = []
        for ticker in tickers:
            volume_score = float(ticker.volume_24h or 0) / max_volume if max_volume > 0 else 0

            # Спред
            spread_pct = None
            if ticker.bid and ticker.ask and ticker.ask > 0:
                spread_pct = float((ticker.ask - ticker.bid) / ticker.ask) * 100
                # Меньше спред = лучше, инвертируем
                spread_score = max(0, 1 - spread_pct / 1)  # Нормализуем, где 1% = 0
            else:
                spread_score = 0.5

            # OI для деривативов (опционально, т.к. не влияет на score)
            oi_score = 0.0
            oi_value = None
            # Пропускаем запрос OI для оптимизации (не влияет на score)
            # Можно включить позже, если понадобится для фильтрации

            # Итоговый score
            score = (
                volume_score * LiquidityConfig.VOLUME_WEIGHT
                + spread_score * LiquidityConfig.SPREAD_WEIGHT
                + oi_score * LiquidityConfig.OI_WEIGHT
            )

            ranked.append(
                RankedInstrument(
                    symbol=ticker.symbol,
                    score=score,
                    volume_24h=ticker.volume_24h,
                    open_interest=oi_value,
                    spread_pct=spread_pct,
                    atr_percentile=None,
                    price_change_pct=None,
                )
            )

        # Сортируем и берём top N
        ranked.sort(key=lambda x: x.score, reverse=True)
        return ranked[:top_n]

    async def _select_by_volatility(
        self,
        market_type: MarketType,
        top_n: int | None = None,
    ) -> list[RankedInstrument]:
        """Отбор по волатильности."""
        top_n = top_n or VolatilityConfig.TOP_N_DEFAULT

        # Получаем тикеры
        tickers = await self.collector.fetch_tickers(None, market_type)

        if not tickers:
            return []

        # Фильтруем USDT пары
        # Поддерживаем оба формата: /USDT (spot) и /USDT:USDT (swap/perpetual для OKX)
        tickers = [
            t for t in tickers 
            if t.symbol.endswith("/USDT") or t.symbol.endswith("/USDT:USDT") or ":USDT" in t.symbol
        ]

        # Исключаем стейблы и низковолатильные пары
        filtered_tickers = []
        for t in tickers:
            # Извлекаем базовый актив (для OKX swap формат: BTC/USDT:USDT -> BTC)
            symbol_parts = t.symbol.split("/")[0]
            base = symbol_parts.split(":")[0].upper()
            if base in STABLE_COIN_BASES:
                continue
            if t.volume_24h and float(t.volume_24h) < MIN_DAILY_VOLUME_USD:
                continue
            filtered_tickers.append(t)

        tickers = filtered_tickers

        # Для полноценного расчёта ATR нужны свечи
        # Упрощённо: используем разницу high-low за 24h (если есть)
        # или просто price change

        ranked = []
        for ticker in tickers:
            # Price change можно посчитать если есть open/close
            # Упрощённо используем volume как proxy для активности
            price_change_pct = None
            atr_percentile = None

            score = 0.5  # базовый score

            if ticker.volume_24h:
                # Большой объём часто коррелирует с волатильностью
                score = min(float(ticker.volume_24h) / 1e9, 1.0)  # Нормализуем

            ranked.append(
                RankedInstrument(
                    symbol=ticker.symbol,
                    score=score,
                    volume_24h=ticker.volume_24h,
                    open_interest=None,
                    spread_pct=None,
                    atr_percentile=atr_percentile,
                    price_change_pct=price_change_pct,
                )
            )

        ranked.sort(key=lambda x: x.score, reverse=True)
        return ranked[:top_n]

    async def _select_auto(
        self,
        market_type: MarketType,
        top_n: int | None = None,
    ) -> list[RankedInstrument]:
        """Автоматический отбор (комбинация)."""
        # Получаем по обоим режимам и объединяем
        liquidity = await self._select_by_liquidity(market_type, top_n)
        volatility = await self._select_by_volatility(market_type, top_n)

        # Объединяем scores
        combined: dict[str, RankedInstrument] = {}

        for instr in liquidity:
            combined[instr.symbol] = instr

        for instr in volatility:
            if instr.symbol in combined:
                # Усредняем score
                existing = combined[instr.symbol]
                combined[instr.symbol] = RankedInstrument(
                    symbol=instr.symbol,
                    score=(existing.score + instr.score) / 2,
                    volume_24h=existing.volume_24h or instr.volume_24h,
                    open_interest=existing.open_interest,
                    spread_pct=existing.spread_pct,
                    atr_percentile=instr.atr_percentile,
                    price_change_pct=instr.price_change_pct,
                )
            else:
                combined[instr.symbol] = instr

        result = list(combined.values())
        result.sort(key=lambda x: x.score, reverse=True)

        return result[:top_n or 25]


async def get_ranked_instruments(
    exchange: Exchange,
    market_type: MarketType,
    mode: SelectionMode,
    top_n: int | None = None,
    timeout: float = 120.0,  # Увеличили таймаут для Bybit и других медленных бирж
) -> list[RankedInstrument]:
    """
    Получить отранжированный список инструментов.

    Args:
        exchange: биржа
        market_type: тип рынка
        mode: режим отбора
        top_n: количество
        timeout: таймаут в секундах

    Returns:
        список RankedInstrument
    """
    import asyncio

    collector = get_collector(exchange)
    selector = InstrumentSelector(collector)

    try:
        return await asyncio.wait_for(
            selector.select_instruments(market_type, mode, top_n),
            timeout=timeout,
        )
    except TimeoutError:
        logger.error(f"Timeout fetching instruments from {exchange.value}")
        return []

