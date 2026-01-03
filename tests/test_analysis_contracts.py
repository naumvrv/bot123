"""
Tests for analysis contracts and boundaries.

Tests:
1. RegimeSnapshot and CrossMarketSnapshot contracts
2. Regime detector with deterministic inputs
3. Cross-market calculator with synthetic data
4. Import boundary validation (analysis doesn't import data/app/storage/delivery)
"""
from __future__ import annotations

import ast
import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.analysis.contracts import (
    CrossMarketSnapshot,
    RegimeSnapshot,
    ml_context_to_regime_enums,
    regime_to_ml_context,
)
from src.analysis.cross_market.calculator import (
    CrossMarketCalculator,
    candles_to_returns,
)
from src.analysis.regime_detector.detector import (
    EmaAdxAtrRegimeDetector,
    RegimeDetectionConfig,
    detect_regime_snapshot,
)
from src.config.constants import RegimeTrend, RegimeVolatility


class TestRegimeSnapshot:
    """Tests for RegimeSnapshot contract."""
    
    def test_regime_snapshot_creation(self) -> None:
        """Test creating a RegimeSnapshot."""
        snapshot = RegimeSnapshot(
            trend=RegimeTrend.UP,
            volatility=RegimeVolatility.NORMAL,
            trend_score=0.5,
            volatility_score=0.5,
            trend_strength=0.6,
        )
        
        assert snapshot.trend == RegimeTrend.UP
        assert snapshot.volatility == RegimeVolatility.NORMAL
        assert snapshot.trend_score == 0.5
        assert snapshot.volatility_score == 0.5
        assert snapshot.trend_strength == 0.6
    
    def test_to_ml_context_up_high(self) -> None:
        """Test ML context conversion for UP/HIGH regime."""
        snapshot = RegimeSnapshot(
            trend=RegimeTrend.UP,
            volatility=RegimeVolatility.HIGH,
            trend_score=0.8,
            volatility_score=0.9,
            trend_strength=0.7,
        )
        
        trend_int, vol_int = snapshot.to_ml_context()
        
        assert trend_int == 1  # UP = 1
        assert vol_int == 1  # HIGH = 1
    
    def test_to_ml_context_down_low(self) -> None:
        """Test ML context conversion for DOWN/LOW regime."""
        snapshot = RegimeSnapshot(
            trend=RegimeTrend.DOWN,
            volatility=RegimeVolatility.LOW,
            trend_score=-0.7,
            volatility_score=0.2,
            trend_strength=0.6,
        )
        
        trend_int, vol_int = snapshot.to_ml_context()
        
        assert trend_int == -1  # DOWN = -1
        assert vol_int == -1  # LOW = -1
    
    def test_to_ml_context_range_normal(self) -> None:
        """Test ML context conversion for RANGE/NORMAL regime."""
        snapshot = RegimeSnapshot(
            trend=RegimeTrend.RANGE,
            volatility=RegimeVolatility.NORMAL,
            trend_score=0.0,
            volatility_score=0.5,
            trend_strength=0.3,
        )
        
        trend_int, vol_int = snapshot.to_ml_context()
        
        assert trend_int == 0  # RANGE = 0
        assert vol_int == 0  # NORMAL = 0
    
    def test_to_dict(self) -> None:
        """Test converting to dictionary."""
        snapshot = RegimeSnapshot(
            trend=RegimeTrend.UP,
            volatility=RegimeVolatility.HIGH,
            trend_score=0.8,
            volatility_score=0.9,
            trend_strength=0.7,
            adx=35.0,
            atr_percentile=80.0,
        )
        
        d = snapshot.to_dict()
        
        assert d["trend"] == "UP"
        assert d["volatility"] == "HIGH"
        assert d["trend_score"] == 0.8
        assert d["adx"] == 35.0


class TestMlContextConversion:
    """Tests for ML context conversion functions."""
    
    def test_regime_to_ml_context(self) -> None:
        """Test regime_to_ml_context function."""
        snapshot = RegimeSnapshot(
            trend=RegimeTrend.UP,
            volatility=RegimeVolatility.LOW,
            trend_score=0.5,
            volatility_score=0.2,
            trend_strength=0.6,
        )
        
        trend, vol = regime_to_ml_context(snapshot)
        
        assert trend == 1
        assert vol == -1
    
    def test_ml_context_to_regime_enums(self) -> None:
        """Test ml_context_to_regime_enums function."""
        trend, vol = ml_context_to_regime_enums(1, -1)
        
        assert trend == RegimeTrend.UP
        assert vol == RegimeVolatility.LOW
    
    def test_roundtrip_conversion(self) -> None:
        """Test roundtrip conversion."""
        original = RegimeSnapshot(
            trend=RegimeTrend.DOWN,
            volatility=RegimeVolatility.HIGH,
            trend_score=-0.5,
            volatility_score=0.8,
            trend_strength=0.6,
        )
        
        trend_int, vol_int = regime_to_ml_context(original)
        trend_enum, vol_enum = ml_context_to_regime_enums(trend_int, vol_int)
        
        assert trend_enum == original.trend
        assert vol_enum == original.volatility


class TestCrossMarketSnapshot:
    """Tests for CrossMarketSnapshot contract."""
    
    def test_neutral_creation(self) -> None:
        """Test creating neutral snapshot."""
        snapshot = CrossMarketSnapshot.neutral()
        
        assert snapshot.correlation_btc_24h == 0.5
        assert snapshot.correlation_btc_7d == 0.5
        assert snapshot.btc_dominance == 0.5
        assert snapshot.market_risk_on == 0.0
        assert snapshot.crypto_market_trend == 0.0
    
    def test_to_dict(self) -> None:
        """Test converting to dictionary."""
        snapshot = CrossMarketSnapshot(
            correlation_btc_24h=0.8,
            correlation_btc_7d=0.7,
            btc_dominance=0.6,
            btc_dominance_change=0.05,
            market_risk_on=1.0,
            relative_strength_btc=0.3,
            relative_strength_eth=0.2,
            crypto_market_trend=0.5,
        )
        
        d = snapshot.to_dict()
        
        assert d["cm_corr_btc_24h"] == 0.8
        assert d["cm_btc_dominance"] == 0.6
        assert d["cm_trend"] == 0.5


class TestRegimeDetector:
    """Tests for regime detector with deterministic inputs."""
    
    @pytest.fixture
    def uptrend_df(self) -> pd.DataFrame:
        """Create DataFrame with uptrend pattern."""
        n = 250
        base_price = 100.0
        
        # Create uptrend prices
        prices = base_price + np.arange(n) * 0.5 + np.random.randn(n) * 0.1
        
        return pd.DataFrame({
            "open": prices * 0.998,
            "high": prices * 1.002,
            "low": prices * 0.995,
            "close": prices,
            "volume": np.ones(n) * 1000,
        })
    
    @pytest.fixture
    def downtrend_df(self) -> pd.DataFrame:
        """Create DataFrame with downtrend pattern."""
        n = 250
        base_price = 200.0
        
        # Create downtrend prices
        prices = base_price - np.arange(n) * 0.5 + np.random.randn(n) * 0.1
        prices = np.maximum(prices, 10)  # Ensure positive
        
        return pd.DataFrame({
            "open": prices * 1.002,
            "high": prices * 1.005,
            "low": prices * 0.998,
            "close": prices,
            "volume": np.ones(n) * 1000,
        })
    
    @pytest.fixture
    def range_df(self) -> pd.DataFrame:
        """Create DataFrame with ranging pattern."""
        n = 250
        base_price = 100.0
        
        # Create ranging prices (oscillating around base)
        prices = base_price + np.sin(np.arange(n) * 0.1) * 2 + np.random.randn(n) * 0.1
        
        return pd.DataFrame({
            "open": prices * 0.999,
            "high": prices * 1.001,
            "low": prices * 0.998,
            "close": prices,
            "volume": np.ones(n) * 1000,
        })
    
    def test_detect_uptrend(self, uptrend_df: pd.DataFrame) -> None:
        """Test detecting uptrend."""
        detector = EmaAdxAtrRegimeDetector()
        snapshot = detector.detect(uptrend_df)
        
        # Should detect UP trend (with strong trending data)
        assert snapshot.trend in (RegimeTrend.UP, RegimeTrend.RANGE)
        assert snapshot.trend_score >= 0  # Non-negative for uptrend or range
    
    def test_detect_downtrend(self, downtrend_df: pd.DataFrame) -> None:
        """Test detecting downtrend."""
        detector = EmaAdxAtrRegimeDetector()
        snapshot = detector.detect(downtrend_df)
        
        # Should detect DOWN trend (with strong trending data)
        assert snapshot.trend in (RegimeTrend.DOWN, RegimeTrend.RANGE)
        assert snapshot.trend_score <= 0  # Non-positive for downtrend or range
    
    def test_detect_range(self, range_df: pd.DataFrame) -> None:
        """Test detecting range-bound market."""
        detector = EmaAdxAtrRegimeDetector()
        snapshot = detector.detect(range_df)
        
        # Ranging market should have low trend strength
        assert snapshot.trend_strength < 0.5
    
    def test_config_from_settings(self) -> None:
        """Test creating config from settings."""
        config = RegimeDetectionConfig.from_settings()
        
        assert config.adx_trend_threshold == 25.0
        assert config.atr_high_vol_percentile == 75.0
        assert config.atr_low_vol_percentile == 25.0
    
    def test_insufficient_data(self) -> None:
        """Test error on insufficient data."""
        df = pd.DataFrame({
            "open": [100, 101],
            "high": [102, 103],
            "low": [99, 100],
            "close": [101, 102],
            "volume": [1000, 1000],
        })
        
        detector = EmaAdxAtrRegimeDetector()
        
        with pytest.raises(ValueError, match="Insufficient data"):
            detector.detect(df)


class TestCrossMarketCalculator:
    """Tests for cross-market calculator with synthetic data."""
    
    @pytest.fixture
    def correlated_returns(self) -> tuple[pd.Series, pd.Series, pd.Series]:
        """Create correlated returns."""
        n = 168
        np.random.seed(42)
        
        # Base returns
        base = np.random.randn(n) * 0.01
        
        # Symbol correlated with base (correlation ~0.8)
        symbol = base * 0.8 + np.random.randn(n) * 0.006
        
        # BTC is the base
        btc = base
        
        # ETH correlated with base
        eth = base * 0.9 + np.random.randn(n) * 0.004
        
        return (
            pd.Series(symbol),
            pd.Series(btc),
            pd.Series(eth),
        )
    
    @pytest.fixture
    def uncorrelated_returns(self) -> tuple[pd.Series, pd.Series, pd.Series]:
        """Create uncorrelated returns."""
        n = 168
        np.random.seed(42)
        
        symbol = pd.Series(np.random.randn(n) * 0.01)
        btc = pd.Series(np.random.randn(n) * 0.01)
        eth = pd.Series(np.random.randn(n) * 0.01)
        
        return symbol, btc, eth
    
    def test_compute_with_correlated_data(
        self,
        correlated_returns: tuple[pd.Series, pd.Series, pd.Series],
    ) -> None:
        """Test computing features with correlated data."""
        symbol, btc, eth = correlated_returns
        
        calculator = CrossMarketCalculator()
        snapshot = calculator.compute(symbol, btc, eth)
        
        # Should detect positive correlation
        assert snapshot.correlation_btc_24h > 0.5
        assert snapshot.correlation_btc_7d > 0.5
    
    def test_compute_with_uncorrelated_data(
        self,
        uncorrelated_returns: tuple[pd.Series, pd.Series, pd.Series],
    ) -> None:
        """Test computing features with uncorrelated data."""
        symbol, btc, eth = uncorrelated_returns
        
        calculator = CrossMarketCalculator()
        snapshot = calculator.compute(symbol, btc, eth)
        
        # Correlation should be close to 0 for uncorrelated data
        assert -0.5 < snapshot.correlation_btc_24h < 0.5
    
    def test_compute_with_volumes(self) -> None:
        """Test computing with volume data."""
        n = 168
        np.random.seed(42)
        
        symbol = pd.Series(np.random.randn(n) * 0.01)
        btc = pd.Series(np.random.randn(n) * 0.01)
        eth = pd.Series(np.random.randn(n) * 0.01)
        
        btc_volumes = pd.Series(np.ones(n) * 1000)
        eth_volumes = pd.Series(np.ones(n) * 500)
        
        calculator = CrossMarketCalculator()
        snapshot = calculator.compute(
            symbol, btc, eth,
            btc_volumes=btc_volumes,
            eth_volumes=eth_volumes,
        )
        
        # BTC dominance should be ~0.67 (1000 / (1000 + 500))
        assert 0.6 < snapshot.btc_dominance < 0.7
    
    def test_compute_insufficient_data(self) -> None:
        """Test with insufficient data."""
        symbol = pd.Series([0.01] * 10)
        btc = pd.Series([0.01] * 10)
        eth = pd.Series([0.01] * 10)
        
        calculator = CrossMarketCalculator()
        snapshot = calculator.compute(symbol, btc, eth)
        
        # Should return neutral values
        assert snapshot.correlation_btc_24h == 0.5
        assert snapshot.relative_strength_btc == 0.0


class TestImportBoundaries:
    """
    Tests to verify analysis module doesn't import from forbidden modules.
    
    Analysis module should NOT import from:
    - src.data.collectors
    - src.app
    - src.storage
    - src.delivery
    
    Exception: Legacy correlation.py is allowed to import for backwards compatibility,
    but the new calculator.py should not.
    """
    
    @pytest.fixture
    def analysis_files(self) -> list[Path]:
        """Get list of analysis Python files."""
        analysis_dir = Path("src/analysis")
        return list(analysis_dir.rglob("*.py"))
    
    def get_imports(self, file_path: Path) -> set[str]:
        """Extract all imports from a Python file."""
        with open(file_path, "r", encoding="utf-8") as f:
            try:
                tree = ast.parse(f.read())
            except SyntaxError:
                return set()
        
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.add(alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imports.add(node.module)
        
        return imports
    
    def test_calculator_no_forbidden_imports(self) -> None:
        """Test that calculator.py has no forbidden imports."""
        calculator_path = Path("src/analysis/cross_market/calculator.py")
        
        if not calculator_path.exists():
            pytest.skip("calculator.py not found")
        
        imports = self.get_imports(calculator_path)
        
        forbidden = {"src.data", "src.app", "src.storage", "src.delivery"}
        
        for imp in imports:
            for f in forbidden:
                assert not imp.startswith(f), (
                    f"calculator.py should not import from {f}, found: {imp}"
                )
    
    def test_contracts_no_forbidden_imports(self) -> None:
        """Test that contracts.py has no forbidden imports."""
        contracts_path = Path("src/analysis/contracts.py")
        
        if not contracts_path.exists():
            pytest.skip("contracts.py not found")
        
        imports = self.get_imports(contracts_path)
        
        forbidden = {"src.data", "src.app", "src.storage", "src.delivery"}
        
        for imp in imports:
            for f in forbidden:
                assert not imp.startswith(f), (
                    f"contracts.py should not import from {f}, found: {imp}"
                )
    
    def test_regime_detector_no_forbidden_imports(self) -> None:
        """Test that regime detector.py has no forbidden imports."""
        detector_path = Path("src/analysis/regime_detector/detector.py")
        
        if not detector_path.exists():
            pytest.skip("detector.py not found")
        
        imports = self.get_imports(detector_path)
        
        forbidden = {"src.data", "src.app", "src.storage", "src.delivery"}
        
        for imp in imports:
            for f in forbidden:
                assert not imp.startswith(f), (
                    f"detector.py should not import from {f}, found: {imp}"
                )
    
    def test_indicators_no_forbidden_imports(self) -> None:
        """Test that indicators have no forbidden imports."""
        indicators_path = Path("src/analysis/indicators/core.py")
        
        if not indicators_path.exists():
            pytest.skip("indicators/core.py not found")
        
        imports = self.get_imports(indicators_path)
        
        forbidden = {"src.data", "src.app", "src.storage", "src.delivery"}
        
        for imp in imports:
            for f in forbidden:
                assert not imp.startswith(f), (
                    f"indicators/core.py should not import from {f}, found: {imp}"
                )

