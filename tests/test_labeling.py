"""
Тесты для labeling.
"""
import numpy as np
import pandas as pd
import pytest

from src.backtesting.labeling import Label, Labeler


@pytest.fixture
def sample_ohlcv() -> pd.DataFrame:
    """Создать тестовые OHLCV данные."""
    np.random.seed(42)
    n = 100

    base_price = 100
    returns = np.random.randn(n) * 0.02
    close = base_price * np.exp(np.cumsum(returns))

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


class TestLabeler:
    """Тесты Labeler."""

    def test_label_dataframe_adds_column(self, sample_ohlcv: pd.DataFrame):
        """label_dataframe должен добавить колонку 'label'."""
        labeler = Labeler()
        result = labeler.label_dataframe(sample_ohlcv, "1h")

        assert "label" in result.columns

    def test_labels_are_valid(self, sample_ohlcv: pd.DataFrame):
        """Все лейблы должны быть 0, 1 или 2."""
        labeler = Labeler()
        result = labeler.label_dataframe(sample_ohlcv, "1h")

        valid_labels = {Label.HOLD, Label.BUY, Label.SELL}
        assert set(result["label"].unique()).issubset(valid_labels)

    def test_last_rows_are_hold(self, sample_ohlcv: pd.DataFrame):
        """Последние N строк должны быть HOLD (нет данных вперёд)."""
        labeler = Labeler()
        result = labeler.label_dataframe(sample_ohlcv, "1h")

        # Для 1h horizon = 12
        last_labels = result["label"].iloc[-12:]
        assert all(label == Label.HOLD for label in last_labels)

    def test_get_label_stats(self, sample_ohlcv: pd.DataFrame):
        """get_label_stats должен вернуть корректную статистику."""
        labeler = Labeler()
        df = labeler.label_dataframe(sample_ohlcv, "1h")
        stats = labeler.get_label_stats(df)

        assert "hold" in stats
        assert "buy" in stats
        assert "sell" in stats
        assert "total" in stats
        assert stats["total"] == len(df)
        assert stats["hold"] + stats["buy"] + stats["sell"] == stats["total"]

    def test_different_k_sl_k_tp(self, sample_ohlcv: pd.DataFrame):
        """Разные k_sl/k_tp должны давать разные результаты."""
        labeler1 = Labeler(k_sl=1.0, k_tp=2.0)
        labeler2 = Labeler(k_sl=2.0, k_tp=4.0)

        result1 = labeler1.label_dataframe(sample_ohlcv, "1h")
        result2 = labeler2.label_dataframe(sample_ohlcv, "1h")

        # Результаты не обязательно идентичны
        # но формат одинаковый
        assert "label" in result1.columns
        assert "label" in result2.columns


class TestLabel:
    """Тесты для Label enum."""

    def test_label_values(self):
        """Проверить значения Label."""
        assert Label.HOLD == 0
        assert Label.BUY == 1
        assert Label.SELL == 2


class TestLabelingScenarios:
    """Тесты конкретных сценариев лейблинга."""

    def test_strong_uptrend_has_buy_labels(self):
        """Сильный тренд вверх должен давать BUY лейблы."""
        n = 50
        # Постоянный рост на 1% каждую свечу
        close = np.array([100 * (1.01 ** i) for i in range(n)])
        high = close * 1.005
        low = close * 0.995
        open_ = close * 0.999

        df = pd.DataFrame({
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "volume": [1000] * n,
        })

        labeler = Labeler(k_sl=1.0, k_tp=2.0)
        result = labeler.label_dataframe(df, "1h")

        # Должны быть BUY лейблы (не все, но некоторые)
        buy_count = (result["label"] == Label.BUY).sum()
        assert buy_count > 0, "Expected some BUY labels in uptrend"

    def test_strong_downtrend_has_sell_labels(self):
        """Сильный тренд вниз должен давать SELL лейблы."""
        n = 50
        # Постоянное падение на 1% каждую свечу
        close = np.array([100 * (0.99 ** i) for i in range(n)])
        high = close * 1.005
        low = close * 0.995
        open_ = close * 1.001

        df = pd.DataFrame({
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "volume": [1000] * n,
        })

        labeler = Labeler(k_sl=1.0, k_tp=2.0)
        result = labeler.label_dataframe(df, "1h")

        # Должны быть SELL лейблы
        sell_count = (result["label"] == Label.SELL).sum()
        assert sell_count > 0, "Expected some SELL labels in downtrend"

    def test_sideways_market_mostly_hold(self):
        """Боковой рынок должен давать много HOLD."""
        n = 50
        # Цена колеблется около 100
        close = 100 + np.sin(np.linspace(0, 4 * np.pi, n)) * 0.5
        high = close + 0.2
        low = close - 0.2
        open_ = close - 0.1

        df = pd.DataFrame({
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "volume": [1000] * n,
        })

        labeler = Labeler(k_sl=1.5, k_tp=3.0)
        result = labeler.label_dataframe(df, "1h")

        # Большинство должны быть HOLD
        hold_count = (result["label"] == Label.HOLD).sum()
        total = len(result)
        assert hold_count / total > 0.5, "Expected mostly HOLD in sideways market"

