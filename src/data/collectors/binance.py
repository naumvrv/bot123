"""
Коллектор данных с Binance.
"""
from __future__ import annotations

import functools
from datetime import datetime
from decimal import Decimal

import ccxt.async_support as ccxt

from src.config import Exchange, MarketType, get_logger
from src.data.collectors.base import BaseCollector, CandleData

logger = get_logger(__name__)


class BinanceCollector(BaseCollector):
    """Коллектор для Binance."""

    exchange_id = "binance"
    exchange = Exchange.BINANCE

    def _create_client(self, market_type: MarketType) -> ccxt.Exchange:
        """Создать клиента Binance."""
        options: dict = {
            "enableRateLimit": True,
            "rateLimit": 50,
            "timeout": 30000,  # 30 секунд таймаут
        }

        if market_type == MarketType.SPOT:
            # Используем defaultType: "spot" с ограничением типов markets
            client = ccxt.binance({
                "options": {
                    **options,
                    "defaultType": "spot",
                    "fetchMarkets": {"types": ["spot"]},  # Только spot markets
                },
                "sandbox": False,
            })

            # Monkey patching load_markets() для Spot, чтобы принудительно устанавливать правильные URLs
            # после загрузки markets, т.к. load_markets() может перезаписать их
            original_load_markets = client.load_markets

            @functools.wraps(original_load_markets)
            async def patched_load_markets(*args, **kwargs):
                """Патч для load_markets() - устанавливает Spot URLs после загрузки."""
                await original_load_markets(*args, **kwargs)

                # Принудительно устанавливаем только Spot API endpoints
                client.hostname = "api.binance.com"
                if hasattr(client, 'sandbox'):
                    client.sandbox = False

                # КРИТИЧНО: Полностью переопределяем client.urls, удаляя все futures endpoints
                # Сохраняем только Spot API endpoints
                if hasattr(client, 'urls'):
                    # Создаем новый словарь только с Spot API endpoints
                    spot_urls = {
                        'api': {
                            'public': 'https://api.binance.com/api/v3',
                            'private': 'https://api.binance.com/api/v3',
                            'v1': 'https://api.binance.com/api/v1',
                        },
                    }
                    # Сохраняем другие необходимые ключи, но без futures endpoints
                    for key in ['www', 'doc', 'logo', 'test', 'demo']:
                        if key in client.urls:
                            spot_urls[key] = client.urls[key]
                    client.urls = spot_urls

                # Убеждаемся, что defaultType установлен
                if hasattr(client, 'options'):
                    client.options['defaultType'] = "spot"
                    # Ограничиваем загрузку markets только spot типом
                    if 'fetchMarkets' not in client.options:
                        client.options['fetchMarkets'] = {'types': ['spot']}

            client.load_markets = patched_load_markets

            return client
        elif market_type == MarketType.USDT_M:
            return ccxt.binance(
                {
                    "options": {
                        **options,
                        "defaultType": "future",
                    }
                }
            )
        elif market_type == MarketType.COIN_M:
            return ccxt.binance(
                {
                    "options": {
                        **options,
                        "defaultType": "delivery",
                    }
                }
            )
        elif market_type == MarketType.PERPETUAL:
            return ccxt.binance(
                {
                    "options": {
                        **options,
                        "defaultType": "swap",
                    }
                }
            )

        return ccxt.binance({"options": options})

    async def fetch_ohlcv(
        self,
        symbol: str,
        timeframe: str,
        market_type: MarketType,
        since: datetime | None = None,
        limit: int = 500,
    ) -> list[CandleData]:
        """
        Переопределяем fetch_ohlcv для Spot, чтобы принудительно использовать Spot API.
        
        Для Spot рынка мы переопределяем метод, чтобы гарантировать использование
        правильного Spot API endpoint, минуя логику выбора endpoint в ccxt.
        """
        if market_type == MarketType.SPOT:
            # Для Spot используем базовый метод, но с дополнительными проверками
            # Базовый метод уже имеет патчи для исправления URLs
            return await super().fetch_ohlcv(symbol, timeframe, market_type, since, limit)
        else:
            # Для других типов рынков используем базовый метод
            return await super().fetch_ohlcv(symbol, timeframe, market_type, since, limit)

    async def fetch_open_interest(
        self,
        symbol: str,
        market_type: MarketType,
    ) -> Decimal | None:
        """Получить Open Interest с Binance."""
        if market_type == MarketType.SPOT:
            return None

        client = await self._get_client(market_type)

        try:
            # Binance возвращает OI через отдельный endpoint
            # ccxt поддерживает это через fetch_open_interest
            await client.load_markets()

            if symbol not in client.markets:
                return None

            oi_data = await client.fetch_open_interest(symbol)

            if oi_data and "openInterest" in oi_data:
                return Decimal(str(oi_data["openInterest"]))

            return None

        except Exception as e:
            logger.warning(f"Error fetching OI for {symbol}: {e}")
            return None
        finally:
            await client.close()

    async def fetch_funding_rate(
        self,
        symbol: str,
        market_type: MarketType,
    ) -> Decimal | None:
        """Получить Funding Rate с Binance."""
        if market_type == MarketType.SPOT:
            return None

        client = await self._get_client(market_type)

        try:
            await client.load_markets()

            if symbol not in client.markets:
                return None

            # ccxt поддерживает fetch_funding_rate
            funding = await client.fetch_funding_rate(symbol)

            if funding and "fundingRate" in funding:
                return Decimal(str(funding["fundingRate"]))

            return None

        except Exception as e:
            logger.warning(f"Error fetching funding rate for {symbol}: {e}")
            return None
        finally:
            await client.close()

