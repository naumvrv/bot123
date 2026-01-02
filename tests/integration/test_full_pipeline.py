"""
Интеграционные тесты полного ML pipeline.

Тестируют:
- Загрузку данных
- Feature engineering
- ML inference
- Signal generation
- Validation
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from src.analysis.regime_detector import Regime
from src.config import Exchange, MarketType, RegimeTrend, RegimeVolatility, SignalDirection


class TestDataCollection:
    """Тесты сбора данных."""

    @pytest.mark.asyncio
    async def test_collector_factory(self):
        """Тест: фабрика коллекторов возвращает правильные типы."""
        from src.data.collectors import get_collector

        binance = get_collector(Exchange.BINANCE)
        assert binance is not None
        assert binance.exchange == Exchange.BINANCE

    def test_candle_dataclass(self):
        """Тест: Candle dataclass работает корректно."""
        from decimal import Decimal

        from src.data.collectors.base import CandleData

        candle = CandleData(
            timestamp=datetime.now(UTC),
            open=Decimal("100.0"),
            high=Decimal("105.0"),
            low=Decimal("99.0"),
            close=Decimal("103.0"),
            volume=Decimal("1000.0"),
        )

        assert candle.open == Decimal("100.0")
        assert candle.high > candle.low


class TestFeatureEngineering:
    """Тесты feature engineering."""

    def create_sample_df(self, n_rows: int = 300) -> pd.DataFrame:
        """Создать тестовый DataFrame."""
        np.random.seed(42)

        base_price = 100.0
        prices = base_price + np.cumsum(np.random.randn(n_rows) * 0.5)

        return pd.DataFrame({
            "timestamp": pd.date_range(start="2024-01-01", periods=n_rows, freq="1h"),
            "open": prices + np.random.randn(n_rows) * 0.1,
            "high": prices + np.abs(np.random.randn(n_rows) * 0.5),
            "low": prices - np.abs(np.random.randn(n_rows) * 0.5),
            "close": prices,
            "volume": np.random.uniform(100, 1000, n_rows),
        })

    def test_feature_builder_basic(self):
        """Тест: FeatureBuilder создаёт фичи."""
        from src.strategy.ml_engine import FeatureBuilder

        df = self.create_sample_df()
        builder = FeatureBuilder()

        snapshot = builder.build_snapshot(df, "BTC/USDT", "1h")

        assert snapshot is not None
        assert hasattr(snapshot, 'rsi_norm')
        assert hasattr(snapshot, 'atr_norm')
        assert hasattr(snapshot, 'regime_trend')

    def test_feature_builder_array_output(self):
        """Тест: FeaturesSnapshot.to_array() возвращает корректный массив."""
        from src.strategy.ml_engine import FeatureBuilder

        df = self.create_sample_df()
        builder = FeatureBuilder()

        snapshot = builder.build_snapshot(df, "ETH/USDT", "4h")

        assert snapshot is not None

        arr = snapshot.to_array()

        assert isinstance(arr, np.ndarray)
        assert len(arr) > 0
        assert not np.isnan(arr).all()

    def test_build_features_dataframe(self):
        """Тест: build_features возвращает DataFrame."""
        from src.strategy.ml_engine import FeatureBuilder

        df = self.create_sample_df()
        builder = FeatureBuilder()

        features_df = builder.build_features(df, "BTC/USDT", "1h")

        assert isinstance(features_df, pd.DataFrame)
        assert len(features_df) > 0
        assert "rsi_norm" in features_df.columns
        assert "atr_norm" in features_df.columns


class TestLabeling:
    """Тесты labeling."""

    def create_trending_df(self, direction: str = "up", n_rows: int = 500) -> pd.DataFrame:
        """Создать trending DataFrame."""
        np.random.seed(42)

        if direction == "up":
            trend = np.linspace(0, 50, n_rows)
        else:
            trend = np.linspace(50, 0, n_rows)

        noise = np.random.randn(n_rows) * 2
        prices = 100 + trend + noise

        return pd.DataFrame({
            "timestamp": pd.date_range(start="2024-01-01", periods=n_rows, freq="1h"),
            "open": prices + np.random.randn(n_rows) * 0.1,
            "high": prices + np.abs(np.random.randn(n_rows) * 0.5),
            "low": prices - np.abs(np.random.randn(n_rows) * 0.5),
            "close": prices,
            "volume": np.random.uniform(100, 1000, n_rows),
        })

    def test_labeler_creates_labels(self):
        """Тест: Labeler создаёт колонку label."""
        from src.backtesting import Labeler

        df = self.create_trending_df("up")
        labeler = Labeler()

        labeled = labeler.label_dataframe(df, "1h")

        assert "label" in labeled.columns
        assert labeled["label"].isin([0, 1, 2]).all()

    def test_labeler_uptrend_produces_buy_signals(self):
        """Тест: uptrend создаёт больше BUY сигналов."""
        from src.backtesting import Labeler

        df = self.create_trending_df("up")
        labeler = Labeler()

        labeled = labeler.label_dataframe(df, "1h")

        # В uptrend должно быть больше BUY (1) чем SELL (2)
        buy_count = (labeled["label"] == 1).sum()
        sell_count = (labeled["label"] == 2).sum()

        assert buy_count > sell_count


class TestMLModel:
    """Тесты ML модели."""

    def create_synthetic_data(self, n_samples: int = 1000) -> tuple:
        """Создать синтетические данные для тестирования."""
        np.random.seed(42)

        n_features = 20
        X = np.random.randn(n_samples, n_features)

        # Простая зависимость: первые 3 фичи определяют класс
        y = np.zeros(n_samples, dtype=int)
        y[X[:, 0] > 0.5] = 1  # BUY
        y[X[:, 0] < -0.5] = 2  # SELL

        return X, y

    def test_model_training(self):
        """Тест: модель обучается без ошибок."""
        from src.strategy.ml_engine import train_model

        X, y = self.create_synthetic_data()

        model, result = train_model(
            X=X,
            y=y,
            model_type="random_forest",
            save_path=None,  # Не сохраняем
        )

        assert model is not None
        assert result is not None
        assert result.metrics.accuracy > 0

    def test_model_prediction(self):
        """Тест: модель делает предсказания."""
        from src.strategy.ml_engine import train_model

        X, y = self.create_synthetic_data()
        model, _ = train_model(X, y, model_type="random_forest", save_path=None)

        # Предсказание
        predictions = model.predict(X[:10])

        assert len(predictions) == 10
        assert all(p in [0, 1, 2] for p in predictions)

    def test_model_predict_proba(self):
        """Тест: модель возвращает вероятности."""
        from src.strategy.ml_engine import train_model

        X, y = self.create_synthetic_data()
        model, _ = train_model(X, y, model_type="random_forest", save_path=None)

        proba = model.predict_proba(X[:10])

        assert proba.shape == (10, 3)
        assert np.allclose(proba.sum(axis=1), 1.0)


class TestBalancing:
    """Тесты балансировки классов."""

    def create_imbalanced_data(self) -> tuple:
        """Создать несбалансированные данные."""
        np.random.seed(42)

        # 80% HOLD, 10% BUY, 10% SELL
        X = np.random.randn(1000, 10)
        y = np.concatenate([
            np.zeros(800),
            np.ones(100),
            np.full(100, 2),
        ]).astype(int)

        return X, y

    def test_data_balancer_smote(self):
        """Тест: SMOTE балансирует классы."""
        from src.strategy.ml_engine import DataBalancer

        X, y = self.create_imbalanced_data()

        balancer = DataBalancer(strategy="smote")
        X_bal, y_bal = balancer.balance(X, y)

        # После балансировки классы должны быть более равномерными
        unique, counts = np.unique(y_bal, return_counts=True)

        # Проверяем что миноритарные классы увеличились
        assert counts.min() > 100

    def test_class_weights_calculation(self):
        """Тест: правильный расчёт весов классов."""
        from src.strategy.ml_engine import get_class_weights

        y = np.array([0, 0, 0, 0, 1, 2])  # 4 HOLD, 1 BUY, 1 SELL

        weights = get_class_weights(y)

        assert 0 in weights
        assert 1 in weights
        assert 2 in weights

        # BUY и SELL должны иметь больший вес
        assert weights[1] > weights[0]
        assert weights[2] > weights[0]


class TestSignalGeneration:
    """Тесты генерации сигналов."""

    def test_signal_candidate_creation(self):
        """Тест: SignalCandidate создаётся корректно."""
        from decimal import Decimal

        from src.signals.generator import SignalCandidate

        signal = SignalCandidate(
            symbol="BTC/USDT",
            exchange=Exchange.BINANCE,
            market_type=MarketType.SPOT,
            timeframe="1h",
            direction=SignalDirection.BUY,
            confidence=0.75,
            adjusted_confidence=None,
            decision_score=None,
            risk_level=None,
            expected_win_rate=None,
            entry_price=Decimal("50000"),
            entry_zone_low=Decimal("49500"),
            entry_zone_high=Decimal("50500"),
            stop_loss=Decimal("48000"),
            tp1=Decimal("52000"),
            tp2=Decimal("54000"),
            tp3=Decimal("56000"),
            risk_reward=2.5,
            regime=Regime(trend=RegimeTrend.UP, volatility=RegimeVolatility.NORMAL, trend_score=0.5, volatility_score=0.5, trend_strength=0.5),
            reason=["Test signal"],
            features_snapshot=None,
            model_version="test_v1",
            timestamp=datetime.now(UTC),
        )

        assert signal.symbol == "BTC/USDT"
        assert signal.direction == SignalDirection.BUY
        assert signal.confidence == 0.75


class TestValidation:
    """Тесты валидации сигналов."""

    def test_validator_filters_low_confidence(self):
        """Тест: валидатор отфильтровывает низкую уверенность."""
        from decimal import Decimal

        from src.signals.generator import SignalCandidate
        from src.signals.validator import SignalValidator

        validator = SignalValidator(confidence_threshold=0.7, min_rr=2.0)

        low_conf_signal = SignalCandidate(
            symbol="BTC/USDT",
            exchange=Exchange.BINANCE,
            market_type=MarketType.SPOT,
            timeframe="1h",
            direction=SignalDirection.BUY,
            confidence=0.5,  # Ниже порога
            adjusted_confidence=None,
            decision_score=None,
            risk_level=None,
            expected_win_rate=None,
            entry_price=Decimal("50000"),
            entry_zone_low=Decimal("49500"),
            entry_zone_high=Decimal("50500"),
            stop_loss=Decimal("48000"),
            tp1=Decimal("54000"),
            tp2=Decimal("56000"),
            tp3=Decimal("58000"),
            risk_reward=3.0,
            regime=Regime(trend=RegimeTrend.UP, volatility=RegimeVolatility.NORMAL, trend_score=0.5, volatility_score=0.5, trend_strength=0.5),
            reason=["Test"],
            features_snapshot=None,
            model_version="test_v1",
            timestamp=datetime.now(UTC),
            decision_context=None,
            explanation=None,
        )

        result = validator.validate(low_conf_signal)

        assert not result.is_valid
        # Проверяем новый формат rejection_reasons (русский язык с эмодзи)
        rejection_text = result.rejection_reasons[0].lower()
        assert "недостаточная" in rejection_text or "confidence" in rejection_text


class TestEnsemble:
    """Тесты ансамбля моделей."""

    def test_adaptive_ensemble_training(self):
        """Тест: AdaptiveEnsemble обучается."""
        from src.strategy.ml_engine import AdaptiveEnsemble

        np.random.seed(42)
        X = np.random.randn(500, 10)
        y = np.random.randint(0, 3, 500)

        ensemble = AdaptiveEnsemble()
        ensemble.fit(X, y)

        assert ensemble.is_fitted
        assert len(ensemble.base_models) > 0

    def test_adaptive_ensemble_prediction(self):
        """Тест: AdaptiveEnsemble делает предсказания."""
        from src.strategy.ml_engine import AdaptiveEnsemble

        np.random.seed(42)
        X = np.random.randn(500, 10)
        y = np.random.randint(0, 3, 500)

        ensemble = AdaptiveEnsemble()
        ensemble.fit(X, y)

        predictions = ensemble.predict(X[:10])

        assert len(predictions) == 10
        assert all(p in [0, 1, 2] for p in predictions)


class TestCalibration:
    """Тесты калибровки."""

    def test_confidence_calibrator(self):
        """Тест: ConfidenceCalibrator калибрует вероятности."""
        from src.strategy.ml_engine.calibration import ConfidenceCalibrator

        np.random.seed(42)

        # Создаём некалиброванные вероятности
        y_proba = np.random.rand(100, 3)
        y_proba = y_proba / y_proba.sum(axis=1, keepdims=True)

        y_true = np.random.randint(0, 3, 100)

        calibrator = ConfidenceCalibrator(method="isotonic")
        result = calibrator.fit(y_proba, y_true)

        assert calibrator.is_fitted
        assert result.calibrated_ece >= 0


class TestABTesting:
    """Тесты A/B тестирования."""

    def test_ab_framework_setup(self):
        """Тест: ABTestFramework настраивается корректно."""
        from src.testing import ABTestFramework

        framework = ABTestFramework()

        framework.add_variant("control", model=None, traffic_pct=0.5)
        framework.add_variant("treatment", model=None, traffic_pct=0.5)

        assert len(framework.variants) == 2

    def test_ab_consistent_assignment(self):
        """Тест: пользователи получают стабильный вариант."""
        from src.testing import ABTestFramework

        framework = ABTestFramework()
        framework.add_variant("control", model="model_a", traffic_pct=0.5)
        framework.add_variant("treatment", model="model_b", traffic_pct=0.5)
        framework.start()

        # Один и тот же пользователь должен получать один и тот же вариант
        model1 = framework.get_model_for_user(123)
        model2 = framework.get_model_for_user(123)

        assert model1 == model2





