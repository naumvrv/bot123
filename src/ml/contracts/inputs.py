"""
Input contracts для ML predictions.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class PredictionInput:
    """
    Входные данные для ML предсказания.
    
    Immutable dataclass для type-safe передачи в ML модель.
    """
    
    features: np.ndarray
    symbol: str | None = None
    timeframe: str | None = None
    regime_trend: int | None = None
    regime_volatility: int | None = None
    symbol_group: int | None = None
    use_adaptive: bool = True

