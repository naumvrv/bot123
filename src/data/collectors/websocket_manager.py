"""
WebSocket Manager для real-time данных.

Управляет WebSocket подключениями к биржам:
- Binance
- Bybit
- OKX

Обеспечивает:
- Автоматическое переподключение
- Подписки на klines, trades, orderbook
- Callback-based обработка
"""
from __future__ import annotations

import asyncio
import json
from collections import defaultdict
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import aiohttp

from src.config import Exchange, get_logger

logger = get_logger(__name__)


@dataclass
class KlineUpdate:
    """Обновление свечи."""

    symbol: str
    timeframe: str
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    is_closed: bool  # свеча закрылась


@dataclass
class TradeUpdate:
    """Обновление сделки."""

    symbol: str
    price: float
    quantity: float
    side: str  # "buy" или "sell"
    timestamp: datetime


KlineCallback = Callable[[KlineUpdate], Coroutine[Any, Any, None]]
TradeCallback = Callable[[TradeUpdate], Coroutine[Any, Any, None]]


class WebSocketManager:
    """
    Управление WebSocket подключениями к биржам.
    
    Поддерживает:
    - Подписки на klines (свечи)
    - Подписки на trades (сделки)
    - Автоматическое переподключение
    - Heartbeat
    """

    # WebSocket URLs
    WS_URLS = {
        Exchange.BINANCE: "wss://stream.binance.com:9443/ws",
        Exchange.BYBIT: "wss://stream.bybit.com/v5/public/spot",
        Exchange.OKX: "wss://ws.okx.com:8443/ws/v5/public",
    }

    def __init__(
        self,
        exchanges: list[Exchange] | None = None,
        reconnect_delay: float = 5.0,
        heartbeat_interval: float = 30.0,
    ) -> None:
        self.exchanges = exchanges or [Exchange.BINANCE]
        self.reconnect_delay = reconnect_delay
        self.heartbeat_interval = heartbeat_interval

        self._sessions: dict[Exchange, aiohttp.ClientSession] = {}
        self._websockets: dict[Exchange, aiohttp.ClientWebSocketResponse] = {}
        self._subscriptions: dict[Exchange, list[dict]] = defaultdict(list)

        self._kline_callbacks: dict[tuple, list[KlineCallback]] = defaultdict(list)
        self._trade_callbacks: dict[tuple, list[TradeCallback]] = defaultdict(list)

        self._running = False
        self._tasks: list[asyncio.Task] = []

    async def start(self) -> None:
        """Запустить все подключения."""
        self._running = True

        for exchange in self.exchanges:
            task = asyncio.create_task(self._connect_and_run(exchange))
            self._tasks.append(task)

        logger.info(f"WebSocket manager started for {self.exchanges}")

    async def stop(self) -> None:
        """Остановить все подключения."""
        self._running = False

        for task in self._tasks:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

        for ws in self._websockets.values():
            await ws.close()

        for session in self._sessions.values():
            await session.close()

        self._tasks.clear()
        self._websockets.clear()
        self._sessions.clear()

        logger.info("WebSocket manager stopped")

    async def subscribe_klines(
        self,
        exchange: Exchange,
        symbol: str,
        timeframe: str,
        callback: KlineCallback,
    ) -> None:
        """
        Подписаться на обновления свечей.
        
        Args:
            exchange: биржа
            symbol: торговая пара (например, "BTC/USDT")
            timeframe: таймфрейм (например, "1h")
            callback: async функция для обработки обновлений
        """
        key = (exchange, symbol, timeframe)
        self._kline_callbacks[key].append(callback)

        # Формируем подписку
        subscription = self._format_kline_subscription(exchange, symbol, timeframe)
        self._subscriptions[exchange].append(subscription)

        # Если уже подключены, отправляем подписку
        if exchange in self._websockets:
            await self._send_subscription(exchange, subscription)

        logger.info(f"Subscribed to klines: {symbol} {timeframe} on {exchange.value}")

    async def subscribe_trades(
        self,
        exchange: Exchange,
        symbol: str,
        callback: TradeCallback,
    ) -> None:
        """Подписаться на сделки."""
        key = (exchange, symbol)
        self._trade_callbacks[key].append(callback)

        subscription = self._format_trade_subscription(exchange, symbol)
        self._subscriptions[exchange].append(subscription)

        if exchange in self._websockets:
            await self._send_subscription(exchange, subscription)

        logger.info(f"Subscribed to trades: {symbol} on {exchange.value}")

    async def _connect_and_run(self, exchange: Exchange) -> None:
        """Подключиться и обрабатывать сообщения."""
        while self._running:
            try:
                await self._connect(exchange)
                await self._listen(exchange)
            except aiohttp.ClientError as e:
                logger.warning(f"WebSocket error for {exchange.value}: {e}")
            except Exception as e:
                logger.error(f"Unexpected error for {exchange.value}: {e}")

            if self._running:
                logger.info(f"Reconnecting to {exchange.value} in {self.reconnect_delay}s...")
                await asyncio.sleep(self.reconnect_delay)

    async def _connect(self, exchange: Exchange) -> None:
        """Установить WebSocket соединение."""
        if exchange not in self._sessions:
            self._sessions[exchange] = aiohttp.ClientSession()

        url = self.WS_URLS.get(exchange)
        if not url:
            raise ValueError(f"No WebSocket URL for {exchange}")

        session = self._sessions[exchange]
        ws = await session.ws_connect(url, heartbeat=self.heartbeat_interval)
        self._websockets[exchange] = ws

        logger.info(f"Connected to {exchange.value} WebSocket")

        # Отправляем сохранённые подписки
        for subscription in self._subscriptions[exchange]:
            await self._send_subscription(exchange, subscription)

    async def _send_subscription(self, exchange: Exchange, subscription: dict) -> None:
        """Отправить подписку."""
        ws = self._websockets.get(exchange)
        if not ws:
            return

        try:
            await ws.send_json(subscription)
        except Exception as e:
            logger.warning(f"Failed to send subscription: {e}")

    async def _listen(self, exchange: Exchange) -> None:
        """Слушать сообщения от WebSocket."""
        ws = self._websockets[exchange]

        async for msg in ws:
            if msg.type == aiohttp.WSMsgType.TEXT:
                await self._handle_message(exchange, msg.data)
            elif msg.type == aiohttp.WSMsgType.ERROR:
                logger.error(f"WebSocket error: {ws.exception()}")
                break
            elif msg.type == aiohttp.WSMsgType.CLOSED:
                break

    async def _handle_message(self, exchange: Exchange, data: str) -> None:
        """Обработать сообщение."""
        try:
            message = json.loads(data)

            if exchange == Exchange.BINANCE:
                await self._handle_binance_message(message)
            elif exchange == Exchange.BYBIT:
                await self._handle_bybit_message(message)
            elif exchange == Exchange.OKX:
                await self._handle_okx_message(message)

        except json.JSONDecodeError:
            logger.warning(f"Invalid JSON: {data[:100]}")
        except Exception as e:
            logger.error(f"Error handling message: {e}")

    async def _handle_binance_message(self, message: dict) -> None:
        """Обработать сообщение от Binance."""
        # Kline update
        if 'k' in message:
            kline = message['k']
            symbol = kline['s'].replace('USDT', '/USDT')
            timeframe = kline['i']

            update = KlineUpdate(
                symbol=symbol,
                timeframe=timeframe,
                timestamp=datetime.fromtimestamp(kline['t'] / 1000),
                open=float(kline['o']),
                high=float(kline['h']),
                low=float(kline['l']),
                close=float(kline['c']),
                volume=float(kline['v']),
                is_closed=kline['x'],
            )

            key = (Exchange.BINANCE, symbol, timeframe)
            for callback in self._kline_callbacks.get(key, []):
                try:
                    await callback(update)
                except Exception as e:
                    logger.error(f"Kline callback error: {e}")

    async def _handle_bybit_message(self, message: dict) -> None:
        """Обработать сообщение от Bybit."""
        topic = message.get('topic', '')

        if 'kline' in topic:
            data = message.get('data', [{}])[0]

            # Parse topic: kline.1.BTCUSDT
            parts = topic.split('.')
            if len(parts) >= 3:
                timeframe = parts[1]
                symbol = parts[2].replace('USDT', '/USDT')

                update = KlineUpdate(
                    symbol=symbol,
                    timeframe=self._convert_bybit_timeframe(timeframe),
                    timestamp=datetime.fromtimestamp(data.get('start', 0) / 1000),
                    open=float(data.get('open', 0)),
                    high=float(data.get('high', 0)),
                    low=float(data.get('low', 0)),
                    close=float(data.get('close', 0)),
                    volume=float(data.get('volume', 0)),
                    is_closed=data.get('confirm', False),
                )

                key = (Exchange.BYBIT, symbol, update.timeframe)
                for callback in self._kline_callbacks.get(key, []):
                    try:
                        await callback(update)
                    except Exception as e:
                        logger.error(f"Kline callback error: {e}")

    async def _handle_okx_message(self, message: dict) -> None:
        """Обработать сообщение от OKX."""
        arg = message.get('arg', {})
        data = message.get('data', [])

        channel = arg.get('channel', '')

        if 'candle' in channel:
            for candle in data:
                symbol = arg.get('instId', '').replace('-', '/')

                update = KlineUpdate(
                    symbol=symbol,
                    timeframe=channel.replace('candle', ''),
                    timestamp=datetime.fromtimestamp(int(candle[0]) / 1000),
                    open=float(candle[1]),
                    high=float(candle[2]),
                    low=float(candle[3]),
                    close=float(candle[4]),
                    volume=float(candle[5]),
                    is_closed=candle[8] == '1' if len(candle) > 8 else True,
                )

                key = (Exchange.OKX, symbol, update.timeframe)
                for callback in self._kline_callbacks.get(key, []):
                    try:
                        await callback(update)
                    except Exception as e:
                        logger.error(f"Kline callback error: {e}")

    def _format_kline_subscription(
        self,
        exchange: Exchange,
        symbol: str,
        timeframe: str,
    ) -> dict:
        """Сформировать сообщение подписки на klines."""
        if exchange == Exchange.BINANCE:
            # btcusdt@kline_1h
            stream = f"{symbol.replace('/', '').lower()}@kline_{timeframe}"
            return {
                "method": "SUBSCRIBE",
                "params": [stream],
                "id": 1,
            }

        elif exchange == Exchange.BYBIT:
            return {
                "op": "subscribe",
                "args": [f"kline.{self._convert_timeframe_to_bybit(timeframe)}.{symbol.replace('/', '')}"],
            }

        elif exchange == Exchange.OKX:
            return {
                "op": "subscribe",
                "args": [{
                    "channel": f"candle{timeframe}",
                    "instId": symbol.replace('/', '-'),
                }],
            }

        return {}

    def _format_trade_subscription(
        self,
        exchange: Exchange,
        symbol: str,
    ) -> dict:
        """Сформировать сообщение подписки на trades."""
        if exchange == Exchange.BINANCE:
            stream = f"{symbol.replace('/', '').lower()}@trade"
            return {
                "method": "SUBSCRIBE",
                "params": [stream],
                "id": 2,
            }

        elif exchange == Exchange.BYBIT:
            return {
                "op": "subscribe",
                "args": [f"publicTrade.{symbol.replace('/', '')}"],
            }

        elif exchange == Exchange.OKX:
            return {
                "op": "subscribe",
                "args": [{
                    "channel": "trades",
                    "instId": symbol.replace('/', '-'),
                }],
            }

        return {}

    def _convert_timeframe_to_bybit(self, timeframe: str) -> str:
        """Конвертировать таймфрейм в формат Bybit."""
        mapping = {
            "1m": "1",
            "5m": "5",
            "15m": "15",
            "1h": "60",
            "4h": "240",
            "1d": "D",
        }
        return mapping.get(timeframe, timeframe)

    def _convert_bybit_timeframe(self, timeframe: str) -> str:
        """Конвертировать таймфрейм из формата Bybit."""
        mapping = {
            "1": "1m",
            "5": "5m",
            "15": "15m",
            "60": "1h",
            "240": "4h",
            "D": "1d",
        }
        return mapping.get(timeframe, timeframe)


async def create_websocket_manager(
    exchanges: list[Exchange] | None = None,
) -> WebSocketManager:
    """
    Создать и запустить WebSocket manager.
    
    Args:
        exchanges: список бирж
    
    Returns:
        запущенный WebSocketManager
    """
    manager = WebSocketManager(exchanges=exchanges)
    await manager.start()
    return manager





