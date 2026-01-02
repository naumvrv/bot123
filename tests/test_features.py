"""
Тесты для feature builder.
"""
import numpy as np
import pandas as pd
import pytest

from src.strategy.ml_engine.features import FeatureBuilder, FeaturesSnapshot, get_feature_names


@pytest.fixture
def sample_ohlcv() -> pd.DataFrame:
    """Создать тестовые OHLCV данные."""
    np.random.seed(42)
    n = 300  # Достаточно для EMA200

    base_price = 100
    returns = np.random.randn(n) * 0.02 + 0.001
    close = base_price * np.exp(np.cumsum(returns))

    high = close * (1 + np.abs(np.random.randn(n) * 0.01))
    low = close * (1 - np.abs(np.random.randn(n) * 0.01))
    open_ = close * (1 + np.random.randn(n) * 0.005)
    volume = np.random.uniform(1000, 10000, n)

    return pd.DataFrame({
        "timestamp": pd.date_range("2024-01-01", periods=n, freq="1h"),
        "open": open_,
        "high": high,
        "low": low,
        "close": close,
        "volume": volume,
    })


class TestFeatureBuilder:
    """Тесты FeatureBuilder."""

    def test_build_features_returns_dataframe(self, sample_ohlcv: pd.DataFrame):
        """build_features должен вернуть DataFrame."""
        builder = FeatureBuilder()
        result = builder.build_features(sample_ohlcv, "BTC/USDT", "1h")

        assert isinstance(result, pd.DataFrame)
        assert len(result) == len(sample_ohlcv)

    def test_build_features_has_all_columns(self, sample_ohlcv: pd.DataFrame):
        """DataFrame должен содержать все фичи."""
        builder = FeatureBuilder()
        result = builder.build_features(sample_ohlcv, "BTC/USDT", "1h")

        expected_features = [
            "ema_50_200_ratio", "price_ema50_dist", "ema50_slope", "ema200_slope",
            "hh_hl_flag", "bos_flag", "rsi_norm", "atr_norm", "atr_percentile",
            "candle_body_ratio", "vol_ratio", "vol_delta", "oi_change", "funding_rate",
            "regime_trend", "regime_vol", "trend_strength", "timeframe_id",
            "session_id", "symbol_group",
        ]

        for feat in expected_features:
            assert feat in result.columns, f"Missing feature: {feat}"

    def test_build_features_no_nan_at_end(self, sample_ohlcv: pd.DataFrame):
        """Последние строки не должны содержать NaN."""
        builder = FeatureBuilder()
        result = builder.build_features(sample_ohlcv, "BTC/USDT", "1h")

        # Проверяем последние 10 строк
        last_rows = result.tail(10)
        assert not last_rows.isna().any().any(), "NaN found in last rows"

    def test_build_snapshot_returns_snapshot(self, sample_ohlcv: pd.DataFrame):
        """build_snapshot должен вернуть FeaturesSnapshot."""
        builder = FeatureBuilder()
        result = builder.build_snapshot(sample_ohlcv, "BTC/USDT", "1h")

        assert isinstance(result, FeaturesSnapshot)

    def test_build_snapshot_insufficient_data(self):
        """build_snapshot должен вернуть None при недостатке данных."""
        builder = FeatureBuilder()
        small_df = pd.DataFrame({
            "open": [100, 101],
            "high": [102, 103],
            "low": [99, 100],
            "close": [101, 102],
            "volume": [1000, 1100],
        })

        result = builder.build_snapshot(small_df, "BTC/USDT", "1h")
        assert result is None

    def test_snapshot_to_array(self, sample_ohlcv: pd.DataFrame):
        """to_array должен вернуть numpy array правильной длины."""
        builder = FeatureBuilder()
        snapshot = builder.build_snapshot(sample_ohlcv, "BTC/USDT", "1h")

        array = snapshot.to_array()

        assert isinstance(array, np.ndarray)
        assert len(array) == 20  # 20 фичей

    def test_snapshot_to_dict(self, sample_ohlcv: pd.DataFrame):
        """to_dict должен вернуть словарь с правильными ключами."""
        builder = FeatureBuilder()
        snapshot = builder.build_snapshot(sample_ohlcv, "BTC/USDT", "1h")

        d = snapshot.to_dict()

        assert isinstance(d, dict)
        assert "symbol" in d
        assert "timeframe" in d
        assert "ema_50_200_ratio" in d

    def test_ema_ratio_reasonable(self, sample_ohlcv: pd.DataFrame):
        """EMA ratio должен быть в разумных пределах."""
        builder = FeatureBuilder()
        snapshot = builder.build_snapshot(sample_ohlcv, "BTC/USDT", "1h")

        # EMA ratio обычно близок к 1
        assert 0.5 < snapshot.ema_50_200_ratio < 2.0

    def test_rsi_norm_in_range(self, sample_ohlcv: pd.DataFrame):
        """RSI norm должен быть в диапазоне 0-1."""
        builder = FeatureBuilder()
        snapshot = builder.build_snapshot(sample_ohlcv, "BTC/USDT", "1h")

        assert 0 <= snapshot.rsi_norm <= 1

    def test_atr_percentile_in_range(self, sample_ohlcv: pd.DataFrame):
        """ATR percentile должен быть в диапазоне 0-1."""
        builder = FeatureBuilder()
        snapshot = builder.build_snapshot(sample_ohlcv, "BTC/USDT", "1h")

        assert 0 <= snapshot.atr_percentile <= 1


class TestFeatureNames:
    """Тесты для get_feature_names."""

    def test_returns_list(self):
        """get_feature_names должен вернуть список."""
        names = get_feature_names()
        assert isinstance(names, list)

    def test_correct_count(self):
        """Должно быть 20 фичей."""
        names = get_feature_names()
        assert len(names) == 20

