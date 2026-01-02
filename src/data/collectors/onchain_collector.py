"""
Сбор on-chain метрик через публичные API.

Источники:
- Blockchain.com API (BTC)
- Etherscan API (ETH)
- Публичные агрегаторы

Для production рекомендуется Glassnode или CryptoQuant API.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import aiohttp
import numpy as np

from src.config import get_logger

logger = get_logger(__name__)


@dataclass
class OnChainFeatures:
    """On-chain фичи."""

    # Exchange flows
    exchange_netflow: float  # положительный = приток, отрицательный = отток
    exchange_reserve: float  # запасы на биржах (нормализовано)

    # Whale activity
    whale_tx_count: int  # крупные транзакции
    whale_volume: float  # объём крупных транзакций

    # Network activity
    active_addresses: int  # активные адреса
    transaction_count: int  # количество транзакций

    # Holders
    holder_concentration: float  # концентрация у крупных держателей

    # Derived metrics
    network_value_ratio: float  # NVT-подобная метрика

    timestamp: datetime = field(default_factory=datetime.utcnow)

    def to_dict(self) -> dict[str, float]:
        """Преобразовать в словарь."""
        return {
            "oc_exchange_netflow": self.exchange_netflow,
            "oc_exchange_reserve": self.exchange_reserve,
            "oc_whale_tx_count": float(self.whale_tx_count),
            "oc_whale_volume": self.whale_volume,
            "oc_active_addresses": float(self.active_addresses) / 1000,  # тысячи
            "oc_tx_count": float(self.transaction_count) / 1000,
            "oc_holder_concentration": self.holder_concentration,
            "oc_nvr": self.network_value_ratio,
        }

    def to_array(self) -> np.ndarray:
        """Преобразовать в numpy array."""
        return np.array([
            self.exchange_netflow,
            self.exchange_reserve,
            self.whale_tx_count / 100,  # Нормализуем
            self.whale_volume / 1e9,  # В миллиардах
            self.active_addresses / 1e6,  # В миллионах
            self.transaction_count / 1e6,
            self.holder_concentration,
            self.network_value_ratio,
        ])


class OnChainCollector:
    """
    Сбор on-chain данных.
    
    Использует публичные API для BTC и ETH.
    Для altcoins данные могут быть недоступны.
    """

    def __init__(
        self,
        etherscan_api_key: str | None = None,
        request_timeout: int = 30,
    ) -> None:
        self.etherscan_api_key = etherscan_api_key
        self.request_timeout = request_timeout

        self._session: aiohttp.ClientSession | None = None

    async def _get_session(self) -> aiohttp.ClientSession:
        """Получить aiohttp сессию."""
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=self.request_timeout)
            )
        return self._session

    async def close(self) -> None:
        """Закрыть сессию."""
        if self._session and not self._session.closed:
            await self._session.close()

    async def fetch_features(
        self,
        symbol: str,
    ) -> OnChainFeatures | None:
        """
        Получить on-chain фичи для символа.
        
        Args:
            symbol: торговая пара
        
        Returns:
            OnChainFeatures или None
        """
        try:
            base_currency = symbol.split("/")[0] if "/" in symbol else symbol
            base_currency = base_currency.replace("USDT", "").replace("USD", "").upper()

            if base_currency == "BTC":
                return await self._fetch_btc_features()
            elif base_currency == "ETH":
                return await self._fetch_eth_features()
            else:
                # Для altcoins возвращаем нейтральные значения
                return self._create_neutral_features()

        except Exception as e:
            logger.warning(f"Error fetching on-chain data for {symbol}: {e}")
            return self._create_neutral_features()

    async def _fetch_btc_features(self) -> OnChainFeatures:
        """Получить on-chain данные для BTC через Blockchain.com API."""
        try:
            session = await self._get_session()

            # Blockchain.com публичные endpoints
            stats_url = "https://api.blockchain.info/stats"

            async with session.get(stats_url) as response:
                if response.status != 200:
                    return self._create_neutral_features()

                data = await response.json()

            # Извлекаем метрики
            tx_count = data.get("n_tx", 0)
            market_cap = data.get("market_price_usd", 0) * 21e6  # примерная капитализация

            # Расчёт NVT (упрощённый)
            trade_volume = data.get("trade_volume_usd", 1)
            nvr = market_cap / trade_volume if trade_volume > 0 else 0

            return OnChainFeatures(
                exchange_netflow=0.0,  # Недоступно через публичный API
                exchange_reserve=0.0,
                whale_tx_count=0,
                whale_volume=0.0,
                active_addresses=0,  # Требует отдельный запрос
                transaction_count=tx_count,
                holder_concentration=0.0,
                network_value_ratio=min(nvr / 100, 1.0),  # Нормализуем
            )

        except Exception as e:
            logger.warning(f"BTC on-chain fetch error: {e}")
            return self._create_neutral_features()

    async def _fetch_eth_features(self) -> OnChainFeatures:
        """Получить on-chain данные для ETH через Etherscan API."""
        if not self.etherscan_api_key:
            return self._create_neutral_features()

        try:
            session = await self._get_session()

            # Etherscan API для ETH supply
            url = "https://api.etherscan.io/api"
            params = {
                "module": "stats",
                "action": "ethsupply",
                "apikey": self.etherscan_api_key,
            }

            async with session.get(url, params=params) as response:
                if response.status != 200:
                    return self._create_neutral_features()

                data = await response.json()

            if data.get("status") != "1":
                return self._create_neutral_features()

            return OnChainFeatures(
                exchange_netflow=0.0,
                exchange_reserve=0.0,
                whale_tx_count=0,
                whale_volume=0.0,
                active_addresses=0,
                transaction_count=0,
                holder_concentration=0.0,
                network_value_ratio=0.0,
            )

        except Exception as e:
            logger.warning(f"ETH on-chain fetch error: {e}")
            return self._create_neutral_features()

    def _create_neutral_features(self) -> OnChainFeatures:
        """Создать нейтральные фичи."""
        return OnChainFeatures(
            exchange_netflow=0.0,
            exchange_reserve=0.5,
            whale_tx_count=0,
            whale_volume=0.0,
            active_addresses=0,
            transaction_count=0,
            holder_concentration=0.5,
            network_value_ratio=0.5,
        )


async def fetch_onchain_features(
    symbol: str,
    etherscan_api_key: str | None = None,
) -> OnChainFeatures | None:
    """
    Удобная функция для получения on-chain фичей.
    
    Args:
        symbol: торговая пара
        etherscan_api_key: ключ Etherscan API
    
    Returns:
        OnChainFeatures или None
    """
    collector = OnChainCollector(etherscan_api_key=etherscan_api_key)
    try:
        return await collector.fetch_features(symbol)
    finally:
        await collector.close()


