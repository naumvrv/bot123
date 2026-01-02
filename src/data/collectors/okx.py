"""
Коллектор данных с OKX.
"""
from __future__ import annotations

from decimal import Decimal

import ccxt.async_support as ccxt

from src.config import Exchange, MarketType, get_logger
from src.data.collectors.base import BaseCollector

logger = get_logger(__name__)


class OKXCollector(BaseCollector):
    """Коллектор для OKX."""

    exchange_id = "okx"
    exchange = Exchange.OKX

    def _create_client(self, market_type: MarketType) -> ccxt.Exchange:
        """Создать клиента OKX."""
        options: dict = {
            "enableRateLimit": True,
            "rateLimit": 100,
        }

        if market_type == MarketType.SPOT:
            return ccxt.okx(
                {
                    "options": {
                        **options,
                        "defaultType": "spot",
                    }
                }
            )
        elif market_type in (MarketType.USDT_M, MarketType.PERPETUAL):
            return ccxt.okx(
                {
                    "options": {
                        **options,
                        "defaultType": "swap",
                    }
                }
            )
        elif market_type == MarketType.COIN_M:
            return ccxt.okx(
                {
                    "options": {
                        **options,
                        "defaultType": "swap",
                    }
                }
            )

        return ccxt.okx({"options": options})

    async def fetch_open_interest(
        self,
        symbol: str,
        market_type: MarketType,
    ) -> Decimal | None:
        """Получить Open Interest с OKX."""
        if market_type == MarketType.SPOT:
            return None

        client = await self._get_client(market_type)

        try:
            await client.load_markets()

            if symbol not in client.markets:
                return None

            oi_data = await client.fetch_open_interest(symbol)

            if oi_data and "openInterest" in oi_data:
                return Decimal(str(oi_data["openInterest"]))

            return None

        except Exception as e:
            logger.warning(f"Error fetching OI for {symbol} on OKX: {e}")
            return None
        finally:
            await client.close()

    async def fetch_funding_rate(
        self,
        symbol: str,
        market_type: MarketType,
    ) -> Decimal | None:
        """Получить Funding Rate с OKX."""
        if market_type == MarketType.SPOT:
            return None

        client = await self._get_client(market_type)

        try:
            await client.load_markets()

            if symbol not in client.markets:
                return None

            funding = await client.fetch_funding_rate(symbol)

            if funding and "fundingRate" in funding:
                return Decimal(str(funding["fundingRate"]))

            return None

        except Exception as e:
            logger.warning(f"Error fetching funding rate for {symbol} on OKX: {e}")
            return None
        finally:
            await client.close()

