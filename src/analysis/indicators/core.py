"""
Реализация технических индикаторов.
Все функции — чистые, без inplace операций.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.config import IndicatorConfig


def calculate_ema(
    series: pd.Series,
    period: int,
) -> pd.Series:
    """
    Рассчитать EMA (Exponential Moving Average).

    Args:
        series: ценовой ряд
        period: период EMA

    Returns:
        Series с EMA
    """
    return series.ewm(span=period, adjust=False).mean()


def calculate_atr(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    period: int = IndicatorConfig.ATR_PERIOD,
) -> pd.Series:
    """
    Рассчитать ATR (Average True Range).

    Args:
        high: максимумы
        low: минимумы
        close: цены закрытия
        period: период ATR

    Returns:
        Series с ATR
    """
    prev_close = close.shift(1)

    tr1 = high - low
    tr2 = (high - prev_close).abs()
    tr3 = (low - prev_close).abs()

    true_range = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

    return true_range.ewm(span=period, adjust=False).mean()


def calculate_rsi(
    close: pd.Series,
    period: int = IndicatorConfig.RSI_PERIOD,
) -> pd.Series:
    """
    Рассчитать RSI (Relative Strength Index).

    Args:
        close: цены закрытия
        period: период RSI

    Returns:
        Series с RSI (0-100)
    """
    delta = close.diff()

    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)

    avg_gain = gain.ewm(span=period, adjust=False).mean()
    avg_loss = loss.ewm(span=period, adjust=False).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))

    return rsi.fillna(50)


def calculate_adx(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    period: int = IndicatorConfig.ADX_PERIOD,
) -> pd.Series:
    """
    Рассчитать ADX (Average Directional Index).

    Args:
        high: максимумы
        low: минимумы
        close: цены закрытия
        period: период ADX

    Returns:
        Series с ADX
    """
    plus_dm = high.diff()
    minus_dm = -low.diff()

    plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0.0)
    minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0.0)

    atr = calculate_atr(high, low, close, period)

    plus_di = 100 * (plus_dm.ewm(span=period, adjust=False).mean() / atr)
    minus_di = 100 * (minus_dm.ewm(span=period, adjust=False).mean() / atr)

    dx = 100 * ((plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan))

    adx = dx.ewm(span=period, adjust=False).mean()

    return adx.fillna(0)


def calculate_volume_ma(
    volume: pd.Series,
    period: int = IndicatorConfig.VOLUME_MA_PERIOD,
) -> pd.Series:
    """
    Рассчитать скользящую среднюю объёма.

    Args:
        volume: объёмы
        period: период MA

    Returns:
        Series с Volume MA
    """
    return volume.rolling(window=period).mean()


def calculate_vwap(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    volume: pd.Series,
    period: int = IndicatorConfig.VWAP_PERIOD,
) -> pd.Series:
    """
    Рассчитать VWAP (Volume Weighted Average Price).

    Args:
        high: максимумы
        low: минимумы
        close: цены закрытия
        volume: объёмы
        period: период для rolling VWAP

    Returns:
        Series с VWAP
    """
    typical_price = (high + low + close) / 3
    tp_volume = typical_price * volume

    cumulative_tp_volume = tp_volume.rolling(window=period).sum()
    cumulative_volume = volume.rolling(window=period).sum()

    vwap = cumulative_tp_volume / cumulative_volume.replace(0, np.nan)

    return vwap.fillna(typical_price)


def calculate_slope(
    series: pd.Series,
    period: int = IndicatorConfig.SLOPE_PERIOD,
) -> pd.Series:
    """
    Рассчитать наклон (slope) через линейную регрессию.

    Args:
        series: входной ряд
        period: период для расчёта

    Returns:
        Series с нормализованным наклоном
    """

    def _slope(window: pd.Series) -> float:
        if len(window) < 2:
            return 0.0
        x = np.arange(len(window))
        y = window.values
        # Линейная регрессия
        coeffs = np.polyfit(x, y, 1)
        slope = coeffs[0]
        # Нормализуем относительно среднего значения
        mean_val = np.mean(y)
        if mean_val != 0:
            return slope / mean_val
        return 0.0

    return series.rolling(window=period).apply(_slope, raw=False)


def calculate_percentile(
    series: pd.Series,
    window: int = 100,
) -> pd.Series:
    """
    Рассчитать percentile текущего значения в окне.

    Args:
        series: входной ряд
        window: размер окна

    Returns:
        Series с percentile (0-100)
    """

    def _percentile(window: pd.Series) -> float:
        if len(window) < 2:
            return 50.0
        current = window.iloc[-1]
        return (window < current).sum() / len(window) * 100

    return series.rolling(window=window).apply(_percentile, raw=False)


def calculate_candle_body_ratio(
    open_: pd.Series,
    close: pd.Series,
    high: pd.Series,
    low: pd.Series,
) -> pd.Series:
    """
    Рассчитать отношение тела свечи к диапазону.

    Args:
        open_: цены открытия
        close: цены закрытия
        high: максимумы
        low: минимумы

    Returns:
        Series с body ratio (0-1)
    """
    body = (close - open_).abs()
    range_ = high - low

    return (body / range_.replace(0, np.nan)).fillna(0).clip(0, 1)


def detect_higher_highs_lows(
    high: pd.Series,
    low: pd.Series,
    lookback: int = 5,
) -> pd.Series:
    """
    Определить паттерн Higher High / Higher Low.

    Args:
        high: максимумы
        low: минимумы
        lookback: период для сравнения

    Returns:
        Series: 1 = HH/HL (uptrend), -1 = LH/LL (downtrend), 0 = неопределённо
    """
    high_shift = high.shift(lookback)
    low_shift = low.shift(lookback)

    hh = (high > high_shift).astype(int)
    hl = (low > low_shift).astype(int)
    lh = (high < high_shift).astype(int)
    ll = (low < low_shift).astype(int)

    # HH и HL = uptrend
    uptrend = ((hh == 1) & (hl == 1)).astype(int)
    # LH и LL = downtrend
    downtrend = ((lh == 1) & (ll == 1)).astype(int)

    result = uptrend - downtrend

    return result


def detect_break_of_structure(
    close: pd.Series,
    high: pd.Series,
    low: pd.Series,
    lookback: int = 10,
) -> pd.Series:
    """
    Определить Break of Structure (BOS).

    Args:
        close: цены закрытия
        high: максимумы
        low: минимумы
        lookback: период для определения структурных точек

    Returns:
        Series: 1 = bullish BOS, -1 = bearish BOS, 0 = нет BOS
    """
    # Находим swing high/low
    swing_high = high.rolling(window=lookback, center=True).max()
    swing_low = low.rolling(window=lookback, center=True).min()

    prev_swing_high = swing_high.shift(lookback)
    prev_swing_low = swing_low.shift(lookback)

    # Bullish BOS: close пробивает предыдущий swing high
    bullish_bos = (close > prev_swing_high).astype(int)

    # Bearish BOS: close пробивает предыдущий swing low
    bearish_bos = (close < prev_swing_low).astype(int)

    result = bullish_bos - bearish_bos

    return result.fillna(0).astype(int)

