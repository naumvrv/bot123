"""
Тесты для новых функций из плана улучшений.
"""
import numpy as np
import pandas as pd
import pytest
from datetime import datetime, timedelta

from src.backtesting.backtest import Backtester, CostModel, BacktestResult
from src.backtesting.walk_forward import (
    WalkForwardSplitter,
    aggregate_fold_results,
    FoldResult,
)
from src.data.preprocessors.cleaner import (
    DataQualityChecker,
    MultiExchangeDataNormalizer,
    check_data_quality,
)
from src.monitoring.metrics import AlertConfig, Alert, AlertManager


class TestCostModel:
    """Тесты модели издержек."""

    def test_cost_model_creation(self):
        """Тест создания модели издержек."""
        cost = CostModel(
            commission_pct=0.04,
            slippage_pct=0.02,
            spread_pct=0.01,
            funding_rate_8h=0.01,
        )
        assert cost.commission_pct == 0.04
        assert cost.slippage_pct == 0.02

    def test_cost_model_zero(self):
        """Тест нулевой модели издержек."""
        cost = CostModel.zero()
        assert cost.commission_pct == 0.0
        assert cost.total_round_trip_pct() == 0.0

    def test_round_trip_cost(self):
        """Тест расчёта round-trip издержек."""
        cost = CostModel(
            commission_pct=0.04,
            slippage_pct=0.02,
            spread_pct=0.01,
        )
        total = cost.total_round_trip_pct()
        # Entry: 0.04 + 0.02 + 0.01 = 0.07
        # Exit: 0.04 + 0.02 + 0.01 = 0.07
        # Total: 0.14
        assert total == pytest.approx(0.14)

    def test_funding_cost(self):
        """Тест расчёта funding cost."""
        cost = CostModel(funding_rate_8h=0.01, apply_funding=True)
        
        # За 8 часов
        funding_8h = cost.funding_cost_pct(8.0)
        assert funding_8h == pytest.approx(0.01)

        # За 24 часа (3 периода)
        funding_24h = cost.funding_cost_pct(24.0)
        assert funding_24h == pytest.approx(0.03)


class TestWalkForward:
    """Тесты walk-forward валидации."""

    def test_walk_forward_splitter(self):
        """Тест разбиения на фолды."""
        splitter = WalkForwardSplitter(n_splits=3, gap=5)
        folds = list(splitter.split(n_samples=300))
        
        assert len(folds) == 3
        
        for fold in folds:
            # Проверяем что train < val < test
            assert fold.train_start < fold.train_end
            assert fold.train_end < fold.val_start
            assert fold.val_start < fold.val_end
            assert fold.val_end < fold.test_start
            assert fold.test_start < fold.test_end

    def test_expanding_window(self):
        """Тест expanding window."""
        splitter = WalkForwardSplitter(n_splits=3, gap=0)
        folds = list(splitter.split_expanding(n_samples=300, initial_train_size=100))
        
        assert len(folds) == 3
        
        # В expanding все начинаются с 0
        for fold in folds:
            assert fold.train_start == 0
        
        # Train size должен расти
        train_sizes = [f.get_train_size() for f in folds]
        assert train_sizes[0] < train_sizes[1] < train_sizes[2]

    def test_aggregate_fold_results(self):
        """Тест агрегации результатов."""
        fold_results = [
            FoldResult(
                fold_idx=0,
                train_size=100,
                test_size=50,
                accuracy=0.7,
                precision_buy=0.8,
                recall_buy=0.75,
                f1_buy=0.77,
                precision_sell=0.78,
                recall_sell=0.72,
                f1_sell=0.75,
                winrate=0.6,
                net_expectancy=0.5,
                total_trades=10,
                coverage=0.2,
            ),
            FoldResult(
                fold_idx=1,
                train_size=100,
                test_size=50,
                accuracy=0.75,
                precision_buy=0.82,
                recall_buy=0.78,
                f1_buy=0.8,
                precision_sell=0.8,
                recall_sell=0.74,
                f1_sell=0.77,
                winrate=0.65,
                net_expectancy=0.6,
                total_trades=12,
                coverage=0.25,
            ),
        ]

        result = aggregate_fold_results(fold_results)
        
        assert result.n_folds == 2
        assert result.total_train_samples == 200
        assert result.total_test_samples == 100
        assert result.mean_accuracy == pytest.approx(0.725)
        assert result.mean_winrate == pytest.approx(0.625)
        assert result.total_trades == 22


class TestDataQuality:
    """Тесты QA данных."""

    def test_quality_checker_creation(self):
        """Тест создания checker."""
        checker = DataQualityChecker(
            spike_threshold=5.0,
            max_missing_pct=5.0,
        )
        assert checker.spike_threshold == 5.0
        assert checker.max_missing_pct == 5.0

    def test_quality_check_basic(self):
        """Тест базовой проверки качества."""
        # Создаём простые данные
        dates = pd.date_range('2024-01-01', periods=100, freq='1h')
        df = pd.DataFrame({
            'timestamp': dates,
            'open': np.random.randn(100).cumsum() + 100,
            'high': np.random.randn(100).cumsum() + 102,
            'low': np.random.randn(100).cumsum() + 98,
            'close': np.random.randn(100).cumsum() + 100,
            'volume': np.random.rand(100) * 1000,
        })
        
        report = check_data_quality(df, "BTC/USDT", "1h", "binance")
        
        assert report.symbol == "BTC/USDT"
        assert report.exchange == "binance"
        assert report.timeframe == "1h"
        assert report.total_candles == 100
        assert 0 <= report.quality_score <= 1

    def test_quality_check_with_gaps(self):
        """Тест с пропусками."""
        dates = pd.date_range('2024-01-01', periods=50, freq='1h')
        # Убираем каждую 10-ю свечу
        dates = [d for i, d in enumerate(dates) if i % 10 != 5]
        
        df = pd.DataFrame({
            'timestamp': dates,
            'open': np.ones(len(dates)) * 100,
            'high': np.ones(len(dates)) * 102,
            'low': np.ones(len(dates)) * 98,
            'close': np.ones(len(dates)) * 100,
            'volume': np.ones(len(dates)) * 1000,
        })
        
        report = check_data_quality(df, "ETH/USDT", "1h", "binance")
        
        # Должны быть пропуски
        assert report.missing_candles > 0
        assert report.missing_pct > 0

    def test_normalizer(self):
        """Тест нормализатора."""
        normalizer = MultiExchangeDataNormalizer()
        
        df = pd.DataFrame({
            'time': [1640995200000, 1640998800000],  # Timestamps in ms
            'o': [100.0, 101.0],
            'h': [102.0, 103.0],
            'l': [99.0, 100.0],
            'c': [101.0, 102.0],
            'v': [1000, 1100],
        })
        
        normalized = normalizer.normalize(df, "binance", "BTC/USDT")
        
        # Проверяем стандартные имена колонок
        assert 'timestamp' in normalized.columns
        assert 'open' in normalized.columns
        assert 'high' in normalized.columns
        assert 'low' in normalized.columns
        assert 'close' in normalized.columns
        assert 'volume' in normalized.columns

    def test_exchange_capabilities(self):
        """Тест определения возможностей биржи."""
        normalizer = MultiExchangeDataNormalizer()
        
        binance_cap = normalizer.get_exchange_capabilities("binance")
        assert binance_cap["has_funding"] is True
        assert binance_cap["has_oi"] is True
        
        unknown_cap = normalizer.get_exchange_capabilities("unknown")
        assert unknown_cap["has_funding"] is False


class TestAlertManager:
    """Тесты менеджера алёртов."""

    def test_alert_config_defaults(self):
        """Тест дефолтной конфигурации."""
        config = AlertConfig()
        assert config.min_win_rate == 0.45
        assert config.max_errors_per_hour == 50

    def test_alert_creation(self):
        """Тест создания алёрта."""
        alert = Alert(
            level="warning",
            component="test",
            message="Test alert",
        )
        assert alert.level == "warning"
        assert alert.component == "test"
        assert alert.timestamp is not None

    def test_alert_manager_creation(self):
        """Тест создания менеджера."""
        config = AlertConfig(min_win_rate=0.5)
        manager = AlertManager(config=config)
        assert manager.config.min_win_rate == 0.5

    def test_alert_manager_record_error(self):
        """Тест записи ошибки."""
        manager = AlertManager()
        manager.record_error("test_component", "test_error")
        assert manager._consecutive_errors == 1

    def test_alert_manager_record_success(self):
        """Тест записи успеха (сброс consecutive errors)."""
        manager = AlertManager()
        manager.record_error("test", "error")
        assert manager._consecutive_errors == 1
        
        manager.record_success()
        assert manager._consecutive_errors == 0

    def test_alert_manager_outcome_tracking(self):
        """Тест отслеживания исходов."""
        manager = AlertManager(config=AlertConfig(min_win_rate=0.8))
        
        # Записываем 10 исходов: 5 TP, 5 SL
        for _ in range(5):
            manager.record_outcome("tp")
        for _ in range(5):
            manager.record_outcome("sl")
        
        # WR = 50%, меньше чем min 80%, должен быть алёрт
        assert len(manager._recent_outcomes) == 10

    def test_alert_manager_signal_tracking(self):
        """Тест отслеживания сигналов."""
        manager = AlertManager()
        manager.record_signal()
        
        assert manager._signals_today == 1
        assert manager._last_signal_time is not None

    def test_data_quality_alert(self):
        """Тест алёрта качества данных."""
        alerts_fired = []
        
        def callback(alert: Alert):
            alerts_fired.append(alert)
        
        config = AlertConfig(min_data_quality_score=0.7)
        manager = AlertManager(config=config, alert_callback=callback)
        
        # Записываем низкое качество
        manager.record_data_quality("BTC/USDT", "binance", 0.5, 2.0)
        
        # Должен быть алёрт
        assert len(alerts_fired) > 0
        assert alerts_fired[0].level == "warning"
        assert "quality" in alerts_fired[0].message.lower()


class TestIntegration:
    """Интеграционные тесты."""

    def test_backtest_with_costs(self):
        """Тест бэктеста с издержками."""
        # Создаём простые данные
        dates = pd.date_range('2024-01-01', periods=100, freq='1h')
        df = pd.DataFrame({
            'timestamp': dates,
            'open': 100 + np.random.randn(100).cumsum(),
            'high': 102 + np.random.randn(100).cumsum(),
            'low': 98 + np.random.randn(100).cumsum(),
            'close': 100 + np.random.randn(100).cumsum(),
            'volume': np.random.rand(100) * 1000,
        })
        
        # Фиксируем high >= close и low <= close
        df['high'] = df[['high', 'close']].max(axis=1)
        df['low'] = df[['low', 'close']].min(axis=1)
        
        predictions = pd.Series([0] * 50 + [1] * 25 + [2] * 25)  # HOLD, BUY, SELL
        
        # Бэктест с издержками
        cost_model = CostModel(commission_pct=0.04, slippage_pct=0.02, spread_pct=0.01)
        backtester = Backtester(cost_model=cost_model)
        
        result = backtester.run(
            df=df,
            predictions=predictions,
            timeframe="1h",
            confidence=pd.Series([0.7] * 100),
            confidence_threshold=0.6,
        )
        
        assert isinstance(result, BacktestResult)
        # Net expectancy должен быть меньше gross expectancy из-за издержек
        if result.total_trades > 0:
            assert result.avg_net_pnl <= result.avg_pnl


if __name__ == "__main__":
    pytest.main([__file__, "-v"])




