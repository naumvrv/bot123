"""
Модуль работы с данными.
"""
from src.data.collectors import (
    BaseCollector,
    BinanceCollector,
    BybitCollector,
    CandleData,
    DerivativesData,
    InstrumentSelector,
    OKXCollector,
    RankedInstrument,
    TickerData,
    get_collector,
    get_ranked_instruments,
)

__all__ = [
    "BaseCollector",
    "CandleData",
    "TickerData",
    "DerivativesData",
    "BinanceCollector",
    "BybitCollector",
    "OKXCollector",
    "get_collector",
    "InstrumentSelector",
    "RankedInstrument",
    "get_ranked_instruments",
]

