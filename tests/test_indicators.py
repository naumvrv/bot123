"""
Unit тесты для индикаторов.
"""
import numpy as np
import pandas as pd
import pytest

from src.analysis.indicators.core import (
    calculate_adx,
    calculate_atr,
    calculate_candle_body_ratio,
    calculate_ema,
    calculate_percentile,
    calculate_rsi,
    calculate_slope,
    calculate_volume_ma,
    detect_break_of_structure,
    detect_higher_highs_lows,
)


@pytest.fixture
def sample_ohlcv() -> pd.DataFrame:
    """Создать тестовые OHLCV данные."""
    np.random.seed(42)
    n = 100

    # Генерируем данные с трендом вверх
    base_price = 100
    returns = np.random.randn(n) * 0.02 + 0.001  # Небольшой положительный drift
    close = base_price * np.exp(np.cumsum(returns))

    # Генерируем high/low/open относительно close
    high = close * (1 + np.abs(np.random.randn(n) * 0.01))
    low = close * (1 - np.abs(np.random.randn(n) * 0.01))
    open_ = close * (1 + np.random.randn(n) * 0.005)

    volume = np.random.uniform(1000, 10000, n)

    return pd.DataFrame({
        "open": open_,
        "high": high,
        "low": low,
        "close": close,
        "volume": volume,
    })


class TestEMA:
    """Тесты для EMA."""

    def test_ema_returns_series(self, sample_ohlcv: pd.DataFrame):
        """EMA должна возвращать Series."""
        result = calculate_ema(sample_ohlcv["close"], 10)
        assert isinstance(result, pd.Series)
        assert len(result) == len(sample_ohlcv)

    def test_ema_smoothing(self, sample_ohlcv: pd.DataFrame):
        """EMA должна сглаживать данные."""
        close = sample_ohlcv["close"]
        ema = calculate_ema(close, 10)

        # Дисперсия EMA должна быть меньше дисперсии цены
        assert ema.var() < close.var()

    def test_ema_follows_trend(self, sample_ohlcv: pd.DataFrame):
        """EMA должна следовать за трендом."""
        close = sample_ohlcv["close"]
        ema = calculate_ema(close, 10)

        # Последнее значение EMA должно быть близко к последней цене
        assert abs(ema.iloc[-1] - close.iloc[-1]) / close.iloc[-1] < 0.1


class TestATR:
    """Тесты для ATR."""

    def test_atr_positive(self, sample_ohlcv: pd.DataFrame):
        """ATR должен быть положительным."""
        atr = calculate_atr(
            sample_ohlcv["high"],
            sample_ohlcv["low"],
            sample_ohlcv["close"],
        )
        assert (atr.dropna() >= 0).all()

    def test_atr_reflects_volatility(self):
        """ATR должен отражать волатильность."""
        n = 50

        # Низкая волатильность
        low_vol = pd.DataFrame({
            "high": [100.1] * n,
            "low": [99.9] * n,
            "close": [100.0] * n,
        })
        atr_low = calculate_atr(low_vol["high"], low_vol["low"], low_vol["close"])

        # Высокая волатильность
        high_vol = pd.DataFrame({
            "high": [110.0] * n,
            "low": [90.0] * n,
            "close": [100.0] * n,
        })
        atr_high = calculate_atr(high_vol["high"], high_vol["low"], high_vol["close"])

        assert atr_high.iloc[-1] > atr_low.iloc[-1]


class TestRSI:
    """Тесты для RSI."""

    def test_rsi_range(self, sample_ohlcv: pd.DataFrame):
        """RSI должен быть в диапазоне 0-100."""
        rsi = calculate_rsi(sample_ohlcv["close"])
        valid = rsi.dropna()
        assert (valid >= 0).all()
        assert (valid <= 100).all()

    def test_rsi_overbought_oversold(self):
        """RSI должен показывать перекупленность/перепроданность."""
        n = 50

        # Постоянный рост
        uptrend = pd.Series([100 + i for i in range(n)])
        rsi_up = calculate_rsi(uptrend)
        assert rsi_up.iloc[-1] >= 50

        # Постоянное падение
        downtrend = pd.Series([100 - i for i in range(n)])
        rsi_down = calculate_rsi(downtrend)
        assert rsi_down.iloc[-1] < 50


class TestADX:
    """Тесты для ADX."""

    def test_adx_range(self, sample_ohlcv: pd.DataFrame):
        """ADX должен быть >= 0."""
        adx = calculate_adx(
            sample_ohlcv["high"],
            sample_ohlcv["low"],
            sample_ohlcv["close"],
        )
        valid = adx.dropna()
        assert (valid >= 0).all()

    def test_adx_trending_vs_range(self):
        """ADX должен быть выше в тренде."""
        n = 100

        # Сильный тренд
        trend_close = pd.Series([100 + i * 0.5 for i in range(n)])
        trend_high = trend_close * 1.01
        trend_low = trend_close * 0.99

        adx_trend = calculate_adx(trend_high, trend_low, trend_close)

        # Боковик (range)
        range_close = pd.Series([100 + np.sin(i * 0.5) for i in range(n)])
        range_high = range_close * 1.01
        range_low = range_close * 0.99

        adx_range = calculate_adx(range_high, range_low, range_close)

        # ADX в тренде должен быть выше
        assert adx_trend.iloc[-1] > adx_range.iloc[-1]


class TestVolumeMA:
    """Тесты для Volume MA."""

    def test_volume_ma_smoothing(self, sample_ohlcv: pd.DataFrame):
        """Volume MA должна сглаживать объём."""
        volume = sample_ohlcv["volume"]
        vol_ma = calculate_volume_ma(volume, 10)

        assert vol_ma.var() < volume.var()


class TestSlope:
    """Тесты для Slope."""

    def test_slope_positive_trend(self):
        """Slope должен быть положительным при росте."""
        uptrend = pd.Series([100 + i for i in range(20)])
        slope = calculate_slope(uptrend, 5)
        assert slope.iloc[-1] > 0

    def test_slope_negative_trend(self):
        """Slope должен быть отрицательным при падении."""
        downtrend = pd.Series([100 - i for i in range(20)])
        slope = calculate_slope(downtrend, 5)
        assert slope.iloc[-1] < 0


class TestPercentile:
    """Тесты для Percentile."""

    def test_percentile_range(self, sample_ohlcv: pd.DataFrame):
        """Percentile должен быть в диапазоне 0-100."""
        pct = calculate_percentile(sample_ohlcv["close"], 20)
        valid = pct.dropna()
        assert (valid >= 0).all()
        assert (valid <= 100).all()


class TestCandleBodyRatio:
    """Тесты для Candle Body Ratio."""

    def test_body_ratio_range(self, sample_ohlcv: pd.DataFrame):
        """Body ratio должен быть в диапазоне 0-1."""
        ratio = calculate_candle_body_ratio(
            sample_ohlcv["open"],
            sample_ohlcv["close"],
            sample_ohlcv["high"],
            sample_ohlcv["low"],
        )
        assert (ratio >= 0).all()
        assert (ratio <= 1).all()

    def test_full_body_candle(self):
        """Полное тело (high=close, low=open) = ratio 1."""
        open_ = pd.Series([100.0])
        close = pd.Series([110.0])
        high = pd.Series([110.0])
        low = pd.Series([100.0])

        ratio = calculate_candle_body_ratio(open_, close, high, low)
        assert ratio.iloc[0] == pytest.approx(1.0)


class TestHigherHighsLows:
    """Тесты для HH/HL detection."""

    def test_uptrend_detection(self):
        """Должен определять аптренд (HH/HL)."""
        n = 20
        high = pd.Series([100 + i * 2 for i in range(n)])
        low = pd.Series([99 + i * 2 for i in range(n)])

        result = detect_higher_highs_lows(high, low, lookback=3)
        # Последние значения должны показывать uptrend
        assert result.iloc[-1] == 1

    def test_downtrend_detection(self):
        """Должен определять даунтренд (LH/LL)."""
        n = 20
        high = pd.Series([100 - i * 2 for i in range(n)])
        low = pd.Series([99 - i * 2 for i in range(n)])

        result = detect_higher_highs_lows(high, low, lookback=3)
        assert result.iloc[-1] == -1


class TestBreakOfStructure:
    """Тесты для BOS detection."""

    def test_bos_returns_valid_values(self, sample_ohlcv: pd.DataFrame):
        """BOS должен возвращать -1, 0 или 1."""
        result = detect_break_of_structure(
            sample_ohlcv["close"],
            sample_ohlcv["high"],
            sample_ohlcv["low"],
        )
        assert set(result.dropna().unique()).issubset({-1, 0, 1})

