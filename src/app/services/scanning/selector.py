"""
Instrument selector for market scanning.

Separates "what to scan" (Strategy) from "how to scan" (Execution).
Addresses ERROR-19/23 by decoupling instrument selection from scanning logic.
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from src.config import Exchange, MarketType, SelectionMode, get_logger
from src.data.collectors import get_ranked_instruments

logger = get_logger(__name__)


@runtime_checkable
class InstrumentSelector(Protocol):
    """Protocol for selecting instruments to scan."""
    
    async def select_symbols(
        self,
        exchange: Exchange,
        market_type: MarketType,
        mode: SelectionMode,
        top_n: int,
    ) -> list[str]:
        """
        Select symbols to scan.
        
        Args:
            exchange: Target exchange
            market_type: Market type (spot/futures)
            mode: Selection mode (volume, volatility, etc.)
            top_n: Number of symbols to select
            
        Returns:
            List of symbol strings (e.g., ["BTC/USDT", "ETH/USDT"])
        """
        ...


class RankedInstrumentSelector:
    """
    Instrument selector using ranked instruments from data layer.
    
    Uses existing `get_ranked_instruments` function to select
    top instruments by volume, volatility, or other criteria.
    """
    
    async def select_symbols(
        self,
        exchange: Exchange,
        market_type: MarketType,
        mode: SelectionMode,
        top_n: int,
    ) -> list[str]:
        """
        Select top symbols using ranking.
        
        Args:
            exchange: Target exchange
            market_type: Market type
            mode: Selection mode
            top_n: Number of symbols
            
        Returns:
            List of symbol strings
        """
        logger.debug(
            f"Selecting instruments: exchange={exchange.value}, "
            f"market={market_type.value}, mode={mode.value}, top_n={top_n}"
        )
        
        instruments = await get_ranked_instruments(
            exchange=exchange,
            market_type=market_type,
            mode=mode,
            top_n=top_n,
        )
        
        symbols = [i.symbol for i in instruments]
        logger.info(f"Selected {len(symbols)} instruments for scanning")
        
        return symbols


class StaticInstrumentSelector:
    """
    Static instrument selector for testing or specific symbol lists.
    """
    
    def __init__(self, symbols: list[str]) -> None:
        """
        Initialize with fixed symbol list.
        
        Args:
            symbols: List of symbols to always return
        """
        self._symbols = symbols
    
    async def select_symbols(
        self,
        exchange: Exchange,
        market_type: MarketType,
        mode: SelectionMode,
        top_n: int,
    ) -> list[str]:
        """Return the fixed symbol list (ignoring parameters)."""
        return self._symbols[:top_n] if top_n > 0 else self._symbols


# Default selector instance
_default_selector: InstrumentSelector | None = None


def get_instrument_selector() -> InstrumentSelector:
    """Get the default instrument selector."""
    global _default_selector
    if _default_selector is None:
        _default_selector = RankedInstrumentSelector()
    return _default_selector


def set_instrument_selector(selector: InstrumentSelector) -> None:
    """Set the default instrument selector (for testing)."""
    global _default_selector
    _default_selector = selector

