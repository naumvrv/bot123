"""
Базовый класс для коллекторов данных.
"""
from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import ccxt.async_support as ccxt

from src.config import (
    CCXT_TIMEFRAME_MAP,
    TIMEFRAME_MINUTES,
    Exchange,
    MarketType,
    get_logger,
    get_settings,
)

logger = get_logger(__name__)


@dataclass
class CandleData:
    """Структура данных свечи."""

    timestamp: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal


@dataclass
class TickerData:
    """Данные тикера."""

    symbol: str
    bid: Decimal | None
    ask: Decimal | None
    last: Decimal | None
    volume_24h: Decimal | None
    timestamp: datetime


@dataclass
class DerivativesData:
    """Данные деривативов."""

    symbol: str
    open_interest: Decimal | None
    funding_rate: Decimal | None
    timestamp: datetime


class BaseCollector(ABC):
    """Базовый класс коллектора данных с биржи."""

    exchange_id: str = ""
    exchange: Exchange = Exchange.BINANCE

    def __init__(self) -> None:
        self._client: ccxt.Exchange | None = None
        self._settings = get_settings()

    @abstractmethod
    def _create_client(self, market_type: MarketType) -> ccxt.Exchange:
        """Создать клиента биржи для указанного типа рынка."""
        pass

    async def _get_client(self, market_type: MarketType) -> ccxt.Exchange:
        """Получить или создать клиента."""
        # Для простоты создаём каждый раз новый, т.к. опции зависят от market_type
        # В production можно кешировать по market_type
        return self._create_client(market_type)

    async def close(self) -> None:
        """Закрыть соединение."""
        if self._client:
            await self._client.close()
            self._client = None

    async def fetch_ohlcv(
        self,
        symbol: str,
        timeframe: str,
        market_type: MarketType,
        since: datetime | None = None,
        limit: int = 500,
    ) -> list[CandleData]:
        """
        Получить OHLCV данные.

        Args:
            symbol: торговая пара (BTC/USDT)
            timeframe: таймфрейм (1m, 5m, 15m, 1h, 4h, 1d)
            market_type: тип рынка
            since: начальная дата
            limit: максимум свечей

        Returns:
            список CandleData
        """
        client = await self._get_client(market_type)

        try:
            # Для Binance Spot убеждаемся, что патч применен (если клиент создан заново)
            if market_type == MarketType.SPOT and self.exchange_id == "binance":
                # Проверяем, применен ли патч (проверяем наличие оригинального метода)
                if not hasattr(client.load_markets, '__wrapped__'):
                    # Применяем патч
                    original_load_markets = client.load_markets

                    async def patched_load_markets(*args, **kwargs):
                        """Патч для load_markets() - устанавливает Spot URLs после загрузки."""
                        await original_load_markets(*args, **kwargs)
                        # Принудительно устанавливаем только Spot API
                        client.hostname = "api.binance.com"
                        if hasattr(client, 'sandbox'):
                            client.sandbox = False
                        if hasattr(client, 'urls'):
                            # Удаляем все futures endpoints
                            spot_urls = {
                                'api': {
                                    'public': 'https://api.binance.com/api/v3',
                                    'private': 'https://api.binance.com/api/v3',
                                    'v1': 'https://api.binance.com/api/v1',
                                },
                            }
                            # Сохраняем другие необходимые ключи
                            for key in ['www', 'doc', 'logo', 'test', 'demo']:
                                if key in client.urls:
                                    spot_urls[key] = client.urls[key]
                            client.urls = spot_urls
                        if hasattr(client, 'options'):
                            client.options['defaultType'] = "spot"

                    client.load_markets = patched_load_markets

            # Загружаем рынки ПЕРЕД запросом, чтобы ccxt знал правильные endpoints
            await client.load_markets()

            # КРИТИЧНО: После load_markets() снова проверяем и исправляем URLs
            # на случай, если патч не сработал или ccxt перезаписал их
            if market_type == MarketType.SPOT and self.exchange_id == "binance":
                # Принудительно удаляем все futures endpoints
                if hasattr(client, 'urls'):
                    # Всегда переопределяем URLs, даже если futures endpoints не найдены
                    # Это гарантирует, что только Spot API будет использоваться
                    spot_urls = {
                        'api': {
                            'public': 'https://api.binance.com/api/v3',
                            'private': 'https://api.binance.com/api/v3',
                            'v1': 'https://api.binance.com/api/v1',
                        },
                    }
                    # Сохраняем другие ключи
                    for key in ['www', 'doc', 'logo', 'test', 'demo']:
                        if key in client.urls:
                            spot_urls[key] = client.urls[key]
                    client.urls = spot_urls
                    client.hostname = "api.binance.com"
                    if hasattr(client, 'sandbox'):
                        client.sandbox = False

                # Убеждаемся, что options установлены правильно
                if hasattr(client, 'options'):
                    client.options['defaultType'] = "spot"
                    # Удаляем любые намеки на futures
                    for key in list(client.options.keys()):
                        if 'future' in key.lower() or 'delivery' in key.lower() or 'swap' in key.lower():
                            if key != 'defaultType':
                                del client.options[key]

                # КРИТИЧНО: Переопределяем метод market() чтобы он всегда возвращал spot market
                # Это предотвращает выбор неправильного endpoint на основе типа market
                if hasattr(client, 'market'):
                    original_market = client.market
                    def patched_market(symbol_param):
                        """Патч для market() - принудительно использует spot market."""
                        market = original_market(symbol_param)
                        if market and market.get('type') != 'spot':
                            # Если market не spot, ищем spot версию
                            if symbol_param in client.markets:
                                spot_market = client.markets[symbol_param]
                                if spot_market.get('type') == 'spot':
                                    return spot_market
                        return market
                    client.market = patched_market

                # КРИТИЧНО: Переопределяем метод, который выбирает API endpoint
                # Переопределяем url() метод, если он существует
                if hasattr(client, 'url'):
                    original_url = client.url
                    def patched_url(path, api='public'):
                        """Патч для url() - принудительно использует Spot API."""
                        # Для Spot всегда используем public API endpoint
                        if api in ['public', 'private']:
                            base_url = 'https://api.binance.com/api/v3'
                            return base_url + '/' + path.lstrip('/')
                        return original_url(path, api)
                    client.url = patched_url

            ccxt_tf = CCXT_TIMEFRAME_MAP.get(timeframe, timeframe)
            since_ms = int(since.timestamp() * 1000) if since else None

            # Перед вызовом fetch_ohlcv еще раз проверяем и исправляем URLs
            if market_type == MarketType.SPOT and self.exchange_id == "binance":
                if hasattr(client, 'urls'):
                    # Принудительно устанавливаем только Spot URLs
                    spot_urls = {
                        'api': {
                            'public': 'https://api.binance.com/api/v3',
                            'private': 'https://api.binance.com/api/v3',
                            'v1': 'https://api.binance.com/api/v1',
                        },
                    }
                    for key in ['www', 'doc', 'logo', 'test', 'demo']:
                        if key in client.urls:
                            spot_urls[key] = client.urls[key]
                    client.urls = spot_urls
                    client.hostname = "api.binance.com"

            # Таймаут для запроса: 30 секунд
            data = await asyncio.wait_for(
                client.fetch_ohlcv(
                    symbol=symbol,
                    timeframe=ccxt_tf,
                    since=since_ms,
                    limit=limit,
                ),
                timeout=30.0,
            )

            candles = []
            for row in data:
                ts, o, h, low, c, v = row
                candles.append(
                    CandleData(
                        timestamp=datetime.fromtimestamp(ts / 1000, tz=UTC).replace(tzinfo=None),
                        open=Decimal(str(o)),
                        high=Decimal(str(h)),
                        low=Decimal(str(low)),
                        close=Decimal(str(c)),
                        volume=Decimal(str(v)),
                    )
                )

            return candles

        except TimeoutError:
            logger.error(f"Timeout fetching OHLCV {symbol}: request took more than 30 seconds")
            raise
        except ccxt.NetworkError as e:
            logger.error(f"Network error fetching OHLCV {symbol}: {e}")
            raise
        except ccxt.ExchangeError as e:
            logger.error(f"Exchange error fetching OHLCV {symbol}: {e}")
            raise
        finally:
            await client.close()

    async def fetch_ohlcv_history(
        self,
        symbol: str,
        timeframe: str,
        market_type: MarketType,
        start_date: datetime,
        end_date: datetime | None = None,
    ) -> list[CandleData]:
        """
        Получить историю OHLCV пачками.

        Args:
            symbol: торговая пара
            timeframe: таймфрейм
            market_type: тип рынка
            start_date: начальная дата
            end_date: конечная дата (по умолчанию сейчас)

        Returns:
            список CandleData
        """
        # Проверка активности символа перед загрузкой истории
        client = await self._get_client(market_type)
        await client.load_markets()

        if symbol not in client.markets:
            logger.warning(f"{symbol} not found in markets on {self.exchange_id} {market_type.value}")
            await client.close()
            return []

        market = client.markets[symbol]
        if not market.get('active', True):
            logger.warning(
                f"{symbol} is not active on {self.exchange_id} {market_type.value}. "
                f"Last available data may be limited."
            )
        await client.close()

        end_date = end_date or datetime.now(UTC).replace(tzinfo=None)
        tf_minutes = TIMEFRAME_MINUTES.get(timeframe, 60)
        batch_size = 500
        batch_duration = timedelta(minutes=tf_minutes * batch_size)

        all_candles: list[CandleData] = []
        current_start = start_date
        batch_num = 0
        total_duration = (end_date - start_date).total_seconds() / 3600  # в часах
        last_timestamp = None  # Для отслеживания застревания на одной дате
        stuck_count = 0  # Счетчик застреваний

        logger.debug(
            f"Starting history fetch for {symbol} {timeframe}: "
            f"{start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')} "
            f"({total_duration:.1f} hours, ~{int(total_duration * 60 / tf_minutes / batch_size)} batches)"
        )

        while current_start < end_date:
            batch_num += 1
            batch_start_time = datetime.now()
            progress_pct = ((current_start - start_date).total_seconds() /
                          (end_date - start_date).total_seconds() * 100) if end_date > start_date else 0

            try:
                logger.debug(
                    f"{symbol} {timeframe}: Batch {batch_num} - "
                    f"Fetching from {current_start.strftime('%Y-%m-%d %H:%M')} "
                    f"(progress: {progress_pct:.1f}%)"
                )

                candles = await self.fetch_ohlcv(
                    symbol=symbol,
                    timeframe=timeframe,
                    market_type=market_type,
                    since=current_start,
                    limit=batch_size,
                )

                batch_elapsed = (datetime.now() - batch_start_time).total_seconds()

                if not candles:
                    logger.debug(f"{symbol} {timeframe}: Batch {batch_num} - No data returned, stopping")
                    break

                # Проверка на дубликаты timestamp
                timestamps = [c.timestamp for c in candles]
                unique_timestamps = len(set(timestamps))
                if unique_timestamps < len(candles):
                    logger.warning(
                        f"{symbol} {timeframe}: Batch {batch_num} - "
                        f"Got {len(candles)} candles but only {unique_timestamps} unique timestamps. "
                        f"Removing duplicates."
                    )
                    # Удаляем дубликаты, оставляя последние
                    seen = set()
                    unique_candles = []
                    for c in reversed(candles):
                        if c.timestamp not in seen:
                            seen.add(c.timestamp)
                            unique_candles.insert(0, c)
                    candles = unique_candles

                all_candles.extend(candles)

                # Следующий батч начинается после последней свечи
                last_ts = candles[-1].timestamp

                # Проверка на застревание: если last_ts не изменился (или изменился очень мало)
                if last_timestamp is not None:
                    time_diff = (last_ts - last_timestamp).total_seconds() / 3600  # в часах
                    if time_diff < tf_minutes / 60:  # Если изменилось меньше чем на один таймфрейм
                        stuck_count += 1
                        if stuck_count >= 3:  # Если застряли 3 раза подряд
                            logger.warning(
                                f"{symbol} {timeframe}: Batch {batch_num} - "
                                f"STUCK at {last_ts.strftime('%Y-%m-%d %H:%M')} "
                                f"(got {len(candles)} candles, timestamp not advancing), stopping"
                            )
                            break
                    else:
                        stuck_count = 0  # Сбрасываем счетчик, если прогресс есть
                else:
                    stuck_count = 0

                last_timestamp = last_ts

                # Проверка: если последняя свеча уже достигла или превысила end_date, прекращаем
                if last_ts >= end_date:
                    logger.debug(
                        f"{symbol} {timeframe}: Batch {batch_num} - "
                        f"Last candle {last_ts.strftime('%Y-%m-%d %H:%M')} >= end_date, stopping"
                    )
                    break

                # Проверка: если получили меньше свечей, чем batch_size
                if len(candles) < batch_size:
                    time_to_end = (end_date - last_ts).total_seconds() / 3600  # в часах

                    # Если осталось меньше одного батча до end_date, прекращаем
                    if time_to_end < tf_minutes * batch_size / 60:
                        logger.debug(
                            f"{symbol} {timeframe}: Batch {batch_num} - "
                            f"Got {len(candles)} candles (< {batch_size}), "
                            f"last candle {last_ts.strftime('%Y-%m-%d %H:%M')} close to end_date, stopping"
                        )
                        break

                    # Улучшенная детекция конца данных: если осталось много времени до end_date,
                    # но получили очень мало свечей, это может означать делистинг
                    if time_to_end > tf_minutes * batch_size / 60 and len(candles) < 50:
                        logger.warning(
                            f"{symbol} {timeframe}: Batch {batch_num} - "
                            f"Got only {len(candles)} candles but {time_to_end:.1f}h remaining. "
                            f"Symbol may be delisted or data unavailable after {last_ts.strftime('%Y-%m-%d %H:%M')}"
                        )
                        break

                    # Если получили очень мало свечей (меньше 50), это может означать конец данных
                    if len(candles) < 50:
                        logger.debug(
                            f"{symbol} {timeframe}: Batch {batch_num} - "
                            f"Got only {len(candles)} candles (< 50), likely end of data, stopping"
                        )
                        break

                current_start = last_ts + timedelta(minutes=tf_minutes)

                # КРИТИЧНО: Проверка на застревание - если current_start не изменился
                if current_start == last_ts or current_start <= last_ts:
                    logger.warning(
                        f"{symbol} {timeframe}: Batch {batch_num} - "
                        f"STUCK: current_start ({current_start.strftime('%Y-%m-%d %H:%M')}) "
                        f"not advancing from last_ts ({last_ts.strftime('%Y-%m-%d %H:%M')}), stopping"
                    )
                    break

                # Дополнительная проверка: если current_start уже >= end_date, прекращаем
                if current_start >= end_date:
                    logger.debug(
                        f"{symbol} {timeframe}: Batch {batch_num} - "
                        f"Next start {current_start.strftime('%Y-%m-%d %H:%M')} >= end_date, stopping"
                    )
                    break

                logger.debug(
                    f"{symbol} {timeframe}: Batch {batch_num} - "
                    f"Got {len(candles)} candles in {batch_elapsed:.2f}s, "
                    f"total: {len(all_candles)} candles, "
                    f"next start: {current_start.strftime('%Y-%m-%d %H:%M')}"
                )

                # Rate limiting
                await asyncio.sleep(0.2)

            except TimeoutError:
                batch_elapsed = (datetime.now() - batch_start_time).total_seconds()
                logger.error(
                    f"{symbol} {timeframe}: Batch {batch_num} - "
                    f"TIMEOUT after {batch_elapsed:.1f}s, skipping batch"
                )
                await asyncio.sleep(1)
                # Пропускаем этот батч и продолжаем
                current_start = current_start + batch_duration
                continue
            except Exception as e:
                batch_elapsed = (datetime.now() - batch_start_time).total_seconds()
                logger.error(
                    f"{symbol} {timeframe}: Batch {batch_num} - "
                    f"ERROR after {batch_elapsed:.1f}s: {type(e).__name__}: {e}"
                )
                await asyncio.sleep(1)
                # Пропускаем этот батч и продолжаем
                current_start = current_start + batch_duration
                continue

        logger.debug(
            f"{symbol} {timeframe}: History fetch complete - "
            f"{len(all_candles)} total candles from {batch_num} batches"
        )

        # Фильтруем по end_date
        all_candles = [c for c in all_candles if c.timestamp <= end_date]

        return all_candles

    async def fetch_ticker(
        self,
        symbol: str,
        market_type: MarketType,
    ) -> TickerData | None:
        """
        Получить текущий тикер.

        Args:
            symbol: торговая пара
            market_type: тип рынка

        Returns:
            TickerData или None при ошибке
        """
        client = await self._get_client(market_type)

        try:
            ticker = await client.fetch_ticker(symbol)

            return TickerData(
                symbol=symbol,
                bid=Decimal(str(ticker.get("bid"))) if ticker.get("bid") else None,
                ask=Decimal(str(ticker.get("ask"))) if ticker.get("ask") else None,
                last=Decimal(str(ticker.get("last"))) if ticker.get("last") else None,
                volume_24h=(
                    Decimal(str(ticker.get("quoteVolume")))
                    if ticker.get("quoteVolume")
                    else None
                ),
                timestamp=datetime.now(UTC).replace(tzinfo=None),
            )

        except Exception as e:
            logger.error(f"Error fetching ticker {symbol}: {e}")
            return None
        finally:
            await client.close()

    async def fetch_tickers(
        self,
        symbols: list[str] | None,
        market_type: MarketType,
    ) -> list[TickerData]:
        """
        Получить тикеры для списка символов.

        Args:
            symbols: список символов (None = все)
            market_type: тип рынка

        Returns:
            список TickerData
        """
        client = await self._get_client(market_type)

        try:
            # Таймаут 30 секунд для получения тикеров
            tickers = await asyncio.wait_for(
                client.fetch_tickers(symbols),
                timeout=30.0,
            )

            result = []
            for symbol, ticker in tickers.items():
                result.append(
                    TickerData(
                        symbol=symbol,
                        bid=Decimal(str(ticker.get("bid"))) if ticker.get("bid") else None,
                        ask=Decimal(str(ticker.get("ask"))) if ticker.get("ask") else None,
                        last=Decimal(str(ticker.get("last"))) if ticker.get("last") else None,
                        volume_24h=(
                            Decimal(str(ticker.get("quoteVolume")))
                            if ticker.get("quoteVolume")
                            else None
                        ),
                        timestamp=datetime.now(UTC).replace(tzinfo=None),
                    )
                )

            return result

        except TimeoutError:
            logger.error("Timeout fetching tickers (30s)")
            return []
        except Exception as e:
            logger.error(f"Error fetching tickers: {e}")
            return []
        finally:
            await client.close()

    async def fetch_markets(self, market_type: MarketType) -> list[dict[str, Any]]:
        """
        Получить список доступных рынков.

        Args:
            market_type: тип рынка

        Returns:
            список словарей с информацией о рынках
        """
        client = await self._get_client(market_type)

        try:
            await client.load_markets()
            markets = []

            for symbol, market in client.markets.items():
                if self._is_market_type_match(market, market_type):
                    markets.append(
                        {
                            "symbol": symbol,
                            "base": market.get("base"),
                            "quote": market.get("quote"),
                            "active": market.get("active", True),
                            "type": market.get("type"),
                        }
                    )

            return markets

        except Exception as e:
            logger.error(f"Error fetching markets: {e}")
            return []
        finally:
            await client.close()

    def _is_market_type_match(self, market: dict, market_type: MarketType) -> bool:
        """Проверить соответствие рынка указанному типу."""
        m_type = market.get("type", "")
        m_linear = market.get("linear", False)
        m_inverse = market.get("inverse", False)

        if market_type == MarketType.SPOT:
            return m_type == "spot"
        elif market_type == MarketType.USDT_M:
            return m_type in ("swap", "future") and m_linear
        elif market_type == MarketType.COIN_M:
            return m_type in ("swap", "future") and m_inverse
        elif market_type == MarketType.PERPETUAL:
            return m_type == "swap"

        return False

    @abstractmethod
    async def fetch_open_interest(
        self,
        symbol: str,
        market_type: MarketType,
    ) -> Decimal | None:
        """Получить Open Interest."""
        pass

    @abstractmethod
    async def fetch_funding_rate(
        self,
        symbol: str,
        market_type: MarketType,
    ) -> Decimal | None:
        """Получить Funding Rate."""
        pass

    async def fetch_derivatives_data(
        self,
        symbol: str,
        market_type: MarketType,
    ) -> DerivativesData | None:
        """
        Получить данные деривативов (OI + funding).

        Args:
            symbol: торговая пара
            market_type: тип рынка

        Returns:
            DerivativesData или None
        """
        if market_type == MarketType.SPOT:
            return None

        try:
            oi = await self.fetch_open_interest(symbol, market_type)
            funding = await self.fetch_funding_rate(symbol, market_type)

            return DerivativesData(
                symbol=symbol,
                open_interest=oi,
                funding_rate=funding,
                timestamp=datetime.now(UTC).replace(tzinfo=None),
            )
        except Exception as e:
            logger.error(f"Error fetching derivatives data {symbol}: {e}")
            return None

