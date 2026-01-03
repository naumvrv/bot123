"""
OHLCV DataFrame mapper.

Centralizes conversion from raw candle data to pandas DataFrame.
Addresses ERROR-20 by isolating data format knowledge.
"""
from __future__ import annotations

from typing import Any, Protocol, Sequence, runtime_checkable

import pandas as pd


@runtime_checkable
class CandleProtocol(Protocol):
    """Protocol for candle objects."""
    
    timestamp: Any
    open: Any
    high: Any
    low: Any
    close: Any
    volume: Any


def to_ohlcv_frame(candles: Sequence[CandleProtocol]) -> pd.DataFrame:
    """
    Convert candles to OHLCV DataFrame.
    
    Centralizes the candle -> DataFrame transformation that was
    previously duplicated in scanner.py and manual_scan.py.
    
    Args:
        candles: Sequence of candle objects with OHLCV attributes
        
    Returns:
        DataFrame with columns: timestamp, open, high, low, close, volume
        
    Raises:
        ValueError: If candles is empty
    """
    if not candles:
        raise ValueError("Cannot convert empty candles list to DataFrame")
    
    return pd.DataFrame([
        {
            "timestamp": c.timestamp,
            "open": float(c.open),
            "high": float(c.high),
            "low": float(c.low),
            "close": float(c.close),
            "volume": float(c.volume),
        }
        for c in candles
    ])


def to_ohlcv_frame_from_dicts(candles: Sequence[dict[str, Any]]) -> pd.DataFrame:
    """
    Convert dict candles to OHLCV DataFrame.
    
    Alternative for when candles are already dicts.
    
    Args:
        candles: Sequence of dicts with OHLCV keys
        
    Returns:
        DataFrame with columns: timestamp, open, high, low, close, volume
    """
    if not candles:
        raise ValueError("Cannot convert empty candles list to DataFrame")
    
    return pd.DataFrame([
        {
            "timestamp": c["timestamp"],
            "open": float(c["open"]),
            "high": float(c["high"]),
            "low": float(c["low"]),
            "close": float(c["close"]),
            "volume": float(c["volume"]),
        }
        for c in candles
    ])

