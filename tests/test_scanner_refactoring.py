"""
Tests for scanner refactoring (ERROR-19..25).

Tests:
- Scanning contracts
- Retry logic
- Timeouts
- Signal event service
- OHLCV mapper
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, UTC
from unittest.mock import AsyncMock, MagicMock, patch

import pandas as pd
import pytest

# Test contracts
from src.app.services.scanning.contracts import (
    ScanRequest,
    ScanSymbolResult,
    ScanExecutionStats,
    ScanStatus,
    ScanResultReason,
)

# Test retry
from src.core.retry import with_retry, is_retryable_error

# Test OHLCV mapper
from src.data.mappers.ohlcv_frame import to_ohlcv_frame


# =============================================================================
# Contract Tests
# =============================================================================

class TestScanRequest:
    """Tests for ScanRequest contract."""
    
    def test_valid_request(self):
        """Test creating a valid scan request."""
        request = ScanRequest(
            exchange="binance",
            market_type="spot",
            symbols=["BTC/USDT", "ETH/USDT"],
            timeframes=["1h", "4h"],
            confidence_threshold=0.6,
            min_rr=2.0,
        )
        
        assert request.exchange == "binance"
        assert len(request.symbols) == 2
        assert len(request.timeframes) == 2
    
    def test_empty_symbols_raises(self):
        """Test that empty symbols list raises ValueError."""
        with pytest.raises(ValueError, match="symbols list cannot be empty"):
            ScanRequest(
                exchange="binance",
                market_type="spot",
                symbols=[],
                timeframes=["1h"],
                confidence_threshold=0.6,
                min_rr=2.0,
            )
    
    def test_empty_timeframes_raises(self):
        """Test that empty timeframes list raises ValueError."""
        with pytest.raises(ValueError, match="timeframes list cannot be empty"):
            ScanRequest(
                exchange="binance",
                market_type="spot",
                symbols=["BTC/USDT"],
                timeframes=[],
                confidence_threshold=0.6,
                min_rr=2.0,
            )
    
    def test_invalid_confidence_raises(self):
        """Test that invalid confidence threshold raises ValueError."""
        with pytest.raises(ValueError, match="confidence_threshold must be between 0 and 1"):
            ScanRequest(
                exchange="binance",
                market_type="spot",
                symbols=["BTC/USDT"],
                timeframes=["1h"],
                confidence_threshold=1.5,
                min_rr=2.0,
            )


class TestScanSymbolResult:
    """Tests for ScanSymbolResult contract."""
    
    def test_success_result(self):
        """Test successful result properties."""
        result = ScanSymbolResult(
            symbol="BTC/USDT",
            timeframe="1h",
            reason=ScanResultReason.SUCCESS,
            latency_ms=150.5,
        )
        
        assert result.is_success
        assert not result.is_error
    
    def test_error_result(self):
        """Test error result properties."""
        result = ScanSymbolResult(
            symbol="BTC/USDT",
            timeframe="1h",
            reason=ScanResultReason.ERROR,
            error_message="Connection failed",
        )
        
        assert not result.is_success
        assert result.is_error
    
    def test_timeout_result(self):
        """Test timeout result properties."""
        result = ScanSymbolResult(
            symbol="BTC/USDT",
            timeframe="1h",
            reason=ScanResultReason.TIMEOUT,
        )
        
        assert not result.is_success
        assert result.is_error


class TestScanExecutionStats:
    """Tests for ScanExecutionStats contract."""
    
    def test_error_rate_calculation(self):
        """Test error rate calculation."""
        stats = ScanExecutionStats()
        stats.completed = 100
        stats.errors = 10
        stats.timeouts = 5
        
        assert stats.error_rate == 0.15  # (10 + 5) / 100
    
    def test_error_rate_zero_completed(self):
        """Test error rate with zero completed."""
        stats = ScanExecutionStats()
        assert stats.error_rate == 0.0
    
    def test_update_from_result(self):
        """Test updating stats from result."""
        stats = ScanExecutionStats()
        
        result = ScanSymbolResult(
            symbol="BTC/USDT",
            timeframe="1h",
            reason=ScanResultReason.SUCCESS,
            latency_ms=100.0,
        )
        
        stats.update_from_result(result)
        
        assert stats.completed == 1
        assert stats.success == 1
        assert stats.total_latency_ms == 100.0
    
    def test_to_dict(self):
        """Test stats serialization."""
        stats = ScanExecutionStats()
        stats.total_tasks = 100
        stats.completed = 90
        stats.success = 80
        
        d = stats.to_dict()
        
        assert d["total_tasks"] == 100
        assert d["completed"] == 90
        assert d["success"] == 80


# =============================================================================
# Retry Tests
# =============================================================================

class TestRetry:
    """Tests for retry logic."""
    
    @pytest.mark.asyncio
    async def test_successful_first_attempt(self):
        """Test that successful operation doesn't retry."""
        call_count = 0
        
        async def operation():
            nonlocal call_count
            call_count += 1
            return "success"
        
        result = await with_retry(operation, attempts=3)
        
        assert result == "success"
        assert call_count == 1
    
    @pytest.mark.asyncio
    async def test_retry_on_transient_error(self):
        """Test retry on transient errors."""
        call_count = 0
        
        async def operation():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ConnectionError("Connection reset")
            return "success"
        
        result = await with_retry(
            operation,
            attempts=3,
            base_delay_s=0.01,  # Fast for testing
        )
        
        assert result == "success"
        assert call_count == 3
    
    @pytest.mark.asyncio
    async def test_no_retry_on_non_retryable_error(self):
        """Test that non-retryable errors don't retry."""
        call_count = 0
        
        async def operation():
            nonlocal call_count
            call_count += 1
            raise ValueError("Invalid argument")
        
        with pytest.raises(ValueError):
            await with_retry(operation, attempts=3)
        
        assert call_count == 1  # Only one attempt
    
    @pytest.mark.asyncio
    async def test_max_retries_exhausted(self):
        """Test that error is raised after max retries."""
        call_count = 0
        
        async def operation():
            nonlocal call_count
            call_count += 1
            raise ConnectionError("Connection failed")
        
        with pytest.raises(ConnectionError):
            await with_retry(
                operation,
                attempts=3,
                base_delay_s=0.01,
            )
        
        assert call_count == 3


class TestIsRetryableError:
    """Tests for is_retryable_error function."""
    
    def test_timeout_error(self):
        """Test that TimeoutError is retryable."""
        assert is_retryable_error(asyncio.TimeoutError())
    
    def test_connection_error(self):
        """Test that ConnectionError is retryable."""
        assert is_retryable_error(ConnectionError("reset"))
    
    def test_value_error_not_retryable(self):
        """Test that ValueError is not retryable."""
        assert not is_retryable_error(ValueError("invalid"))
    
    def test_rate_limit_message(self):
        """Test that rate limit errors are detected."""
        exc = Exception("rate limit exceeded")
        assert is_retryable_error(exc)
    
    def test_503_error(self):
        """Test that 503 errors are detected."""
        exc = Exception("503 Service Unavailable")
        assert is_retryable_error(exc)


# =============================================================================
# OHLCV Mapper Tests
# =============================================================================

class TestOHLCVMapper:
    """Tests for OHLCV mapper."""
    
    def test_convert_candles_to_frame(self):
        """Test converting candle objects to DataFrame."""
        @dataclass
        class FakeCandle:
            timestamp: datetime
            open: float
            high: float
            low: float
            close: float
            volume: float
        
        candles = [
            FakeCandle(
                timestamp=datetime(2024, 1, 1, 0, 0, tzinfo=UTC),
                open=100.0,
                high=105.0,
                low=99.0,
                close=104.0,
                volume=1000.0,
            ),
            FakeCandle(
                timestamp=datetime(2024, 1, 1, 1, 0, tzinfo=UTC),
                open=104.0,
                high=108.0,
                low=103.0,
                close=107.0,
                volume=1500.0,
            ),
        ]
        
        df = to_ohlcv_frame(candles)
        
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 2
        assert list(df.columns) == ["timestamp", "open", "high", "low", "close", "volume"]
        assert df["open"].iloc[0] == 100.0
        assert df["close"].iloc[1] == 107.0
    
    def test_empty_candles_raises(self):
        """Test that empty candles list raises ValueError."""
        with pytest.raises(ValueError, match="Cannot convert empty candles"):
            to_ohlcv_frame([])


# =============================================================================
# Signal Event Service Tests
# =============================================================================

class TestSignalEventService:
    """Tests for SignalEventService."""
    
    def test_service_creation(self):
        """Test creating signal event service."""
        from src.app.services.signal_events import SignalEventService
        
        service = SignalEventService()
        assert service.active_signals_count == 0
    
    def test_clear_old_signals(self):
        """Test clearing old signals."""
        from src.app.services.signal_events import SignalEventService
        
        service = SignalEventService()
        
        # Should not raise even with no signals
        cleared = service.clear_old_signals(max_age_hours=24)
        assert cleared == 0


# =============================================================================
# Integration-like Tests
# =============================================================================

class TestScannerIntegration:
    """Integration-like tests for scanner components."""
    
    def test_scan_request_with_all_fields(self):
        """Test ScanRequest with all optional fields."""
        request = ScanRequest(
            exchange="binance",
            market_type="spot",
            symbols=["BTC/USDT"],
            timeframes=["1h"],
            confidence_threshold=0.6,
            min_rr=2.0,
            regime_filter_enabled=True,
            user_id=123,
            request_id="test-123",
        )
        
        assert request.user_id == 123
        assert request.request_id == "test-123"
        assert request.regime_filter_enabled is True

