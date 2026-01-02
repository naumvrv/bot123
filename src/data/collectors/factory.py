"""
Фабрика для создания коллекторов.
"""
from __future__ import annotations

from src.config import Exchange
from src.data.collectors.base import BaseCollector
from src.data.collectors.binance import BinanceCollector
from src.data.collectors.bybit import BybitCollector
from src.data.collectors.okx import OKXCollector

_COLLECTORS: dict[Exchange, type[BaseCollector]] = {
    Exchange.BINANCE: BinanceCollector,
    Exchange.BYBIT: BybitCollector,
    Exchange.OKX: OKXCollector,
}


def get_collector(exchange: Exchange) -> BaseCollector:
    """
    Получить коллектор для указанной биржи.

    Args:
        exchange: идентификатор биржи

    Returns:
        экземпляр коллектора

    Raises:
        ValueError: если биржа не поддерживается
    """
    collector_class = _COLLECTORS.get(exchange)
    if not collector_class:
        raise ValueError(f"Unsupported exchange: {exchange}")

    return collector_class()

