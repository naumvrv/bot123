"""
Tests for ML Runtime module.

Tests cover:
- Input validation (ERROR-62)
- IPC protocol serialization
- Worker client state management
- Metrics recording
"""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest

from src.config.constants import MODEL_FEATURES_COUNT
from src.ml.contracts.validation import (
    InputValidator,
    ValidationResult,
    validate_inference_request,
)
from src.ml.runtime.protocol import (
    InferenceRequest,
    InferenceResponse,
    MessageType,
    PingRequest,
    PingResponse,
    ReadyMessage,
    ShutdownRequest,
    WorkerStatus,
    get_message_type,
    parse_message,
)


class TestInputValidation:
    """Tests for input validation (ERROR-62)."""

    def setup_method(self):
        """Set up test fixtures."""
        self.validator = InputValidator(feature_count=MODEL_FEATURES_COUNT)
        self.valid_features = [0.5] * MODEL_FEATURES_COUNT

    def test_validate_valid_features(self):
        """Valid features should pass validation."""
        result = self.validator.validate_features(self.valid_features)
        assert result.is_valid
        assert not result.errors

    def test_validate_empty_features(self):
        """Empty features should fail validation."""
        result = self.validator.validate_features([])
        assert not result.is_valid
        assert "empty" in result.errors[0].lower()

    def test_validate_none_features(self):
        """None features should fail validation."""
        result = self.validator.validate_features(None)
        assert not result.is_valid

    def test_validate_wrong_count(self):
        """Wrong number of features should fail validation."""
        result = self.validator.validate_features([0.5] * 5)
        assert not result.is_valid
        assert str(MODEL_FEATURES_COUNT) in result.errors[0]

    def test_validate_nan_features(self):
        """Features with NaN should fail validation."""
        features = self.valid_features.copy()
        features[5] = float('nan')
        result = self.validator.validate_features(features)
        assert not result.is_valid
        assert "NaN" in result.errors[0]

    def test_validate_inf_features(self):
        """Features with Inf should fail validation."""
        features = self.valid_features.copy()
        features[5] = float('inf')
        result = self.validator.validate_features(features)
        assert not result.is_valid
        assert "Inf" in result.errors[0]

    def test_validate_extreme_values_warning(self):
        """Extreme values should produce a warning."""
        features = self.valid_features.copy()
        features[0] = 1e7  # Very large value
        result = self.validator.validate_features(features)
        # Should be valid but with warning
        assert result.is_valid
        assert len(result.warnings) > 0
        assert "extreme" in result.warnings[0].lower()

    def test_validate_numpy_array(self):
        """Should accept numpy arrays."""
        arr = np.array(self.valid_features)
        result = self.validator.validate_features(arr)
        assert result.is_valid

    def test_validate_valid_symbol(self):
        """Valid symbols should pass validation."""
        valid_symbols = ["BTC/USDT", "ETH/USDT:USDT", "SOL/USDT"]
        for symbol in valid_symbols:
            result = self.validator.validate_symbol(symbol)
            assert result.is_valid, f"Symbol {symbol} should be valid"

    def test_validate_invalid_symbol(self):
        """Invalid symbols should fail validation."""
        invalid_symbols = ["BTC", "btc/usdt", "BTC-USDT", ""]
        for symbol in invalid_symbols:
            result = self.validator.validate_symbol(symbol)
            assert not result.is_valid, f"Symbol {symbol} should be invalid"

    def test_validate_none_symbol(self):
        """None symbol should pass (optional field)."""
        result = self.validator.validate_symbol(None)
        assert result.is_valid

    def test_validate_valid_timeframe(self):
        """Valid timeframes should pass validation."""
        valid_tfs = ["1m", "5m", "15m", "1h", "4h", "1d"]
        for tf in valid_tfs:
            result = self.validator.validate_timeframe(tf)
            assert result.is_valid, f"Timeframe {tf} should be valid"

    def test_validate_invalid_timeframe(self):
        """Invalid timeframes should fail validation."""
        invalid_tfs = ["10m", "2h", "1w", ""]
        for tf in invalid_tfs:
            result = self.validator.validate_timeframe(tf)
            assert not result.is_valid, f"Timeframe {tf} should be invalid"

    def test_validate_regime_trend(self):
        """Regime trend validation."""
        # Valid values
        for val in [-1, 0, 1]:
            result = self.validator.validate_regime_trend(val)
            assert result.is_valid

        # Invalid values
        for val in [-2, 2, 10]:
            result = self.validator.validate_regime_trend(val)
            assert not result.is_valid

    def test_validate_all_valid(self):
        """validate_all with valid inputs should pass."""
        result = self.validator.validate_all(
            features=self.valid_features,
            symbol="BTC/USDT",
            timeframe="1h",
            regime_trend=1,
            regime_volatility=0,
            symbol_group=0,
        )
        assert result.is_valid
        assert not result.errors

    def test_validate_all_invalid_features(self):
        """validate_all with invalid features should fail."""
        result = self.validator.validate_all(
            features=[],  # Invalid
            symbol="BTC/USDT",
            timeframe="1h",
        )
        assert not result.is_valid

    def test_validate_inference_request_function(self):
        """Test convenience function."""
        result = validate_inference_request(
            features=self.valid_features,
            symbol="BTC/USDT",
            timeframe="1h",
        )
        assert result.is_valid


class TestIPCProtocol:
    """Tests for IPC protocol serialization."""

    def test_inference_request_serialization(self):
        """InferenceRequest should serialize to JSON."""
        request = InferenceRequest(
            request_id="test-123",
            features=[0.1, 0.2, 0.3],
            symbol="BTC/USDT",
            timeframe="1h",
            regime_trend=1,
        )
        json_str = request.to_json()
        
        # Should be valid JSON
        data = json.loads(json_str)
        assert data["type"] == MessageType.INFERENCE.value
        assert data["request_id"] == "test-123"
        assert data["features"] == [0.1, 0.2, 0.3]
        assert data["symbol"] == "BTC/USDT"

    def test_inference_request_from_dict(self):
        """InferenceRequest should deserialize from dict."""
        data = {
            "type": "inference",
            "request_id": "test-456",
            "features": [0.5, 0.6],
            "symbol": "ETH/USDT",
        }
        request = InferenceRequest.from_dict(data)
        
        assert request.request_id == "test-456"
        assert request.features == [0.5, 0.6]
        assert request.symbol == "ETH/USDT"

    def test_inference_response_success(self):
        """InferenceResponse success case."""
        response = InferenceResponse(
            request_id="test-123",
            success=True,
            direction="BUY",
            confidence=0.75,
            model_version="v1.0",
        )
        json_str = response.to_json()
        data = json.loads(json_str)
        
        assert data["success"] is True
        assert data["direction"] == "BUY"
        assert data["confidence"] == 0.75

    def test_inference_response_error(self):
        """InferenceResponse error case."""
        response = InferenceResponse.error_response(
            request_id="test-123",
            error="Model not loaded",
        )
        
        assert not response.success
        assert response.error == "Model not loaded"
        assert response.direction is None

    def test_ping_request_serialization(self):
        """PingRequest should serialize correctly."""
        request = PingRequest(request_id="ping-1")
        json_str = request.to_json()
        data = json.loads(json_str)
        
        assert data["type"] == MessageType.PING.value
        assert data["request_id"] == "ping-1"

    def test_ping_response_serialization(self):
        """PingResponse should serialize correctly."""
        response = PingResponse(
            request_id="ping-1",
            status=WorkerStatus.READY.value,
            model_version="v1.0",
            uptime_seconds=120.5,
        )
        json_str = response.to_json()
        data = json.loads(json_str)
        
        assert data["status"] == "ready"
        assert data["uptime_seconds"] == 120.5

    def test_ready_message_serialization(self):
        """ReadyMessage should serialize correctly."""
        message = ReadyMessage(
            model_version="v1.0",
            model_loaded=True,
        )
        json_str = message.to_json()
        data = json.loads(json_str)
        
        assert data["type"] == MessageType.READY.value
        assert data["model_loaded"] is True

    def test_parse_message(self):
        """parse_message should handle valid JSON."""
        json_str = '{"type": "pong", "request_id": "123"}'
        data = parse_message(json_str)
        assert data["type"] == "pong"

    def test_get_message_type(self):
        """get_message_type should return correct type."""
        data = {"type": "inference"}
        assert get_message_type(data) == MessageType.INFERENCE
        
        data = {"type": "pong"}
        assert get_message_type(data) == MessageType.PONG
        
        data = {"type": "unknown"}
        assert get_message_type(data) is None

    def test_shutdown_request(self):
        """ShutdownRequest should serialize correctly."""
        request = ShutdownRequest()
        request.request_id = "shutdown-1"
        json_str = request.to_json()
        data = json.loads(json_str)
        
        assert data["type"] == MessageType.SHUTDOWN.value


class TestWorkerStats:
    """Tests for WorkerStats dataclass."""

    def test_avg_inference_time_empty(self):
        """Average inference time should be 0 when empty."""
        from src.ml.runtime.client import WorkerStats
        
        stats = WorkerStats()
        assert stats.avg_inference_time_ms == 0.0

    def test_avg_inference_time_with_data(self):
        """Average inference time calculation."""
        from src.ml.runtime.client import WorkerStats
        
        stats = WorkerStats()
        stats.inference_times_ms.extend([10.0, 20.0, 30.0])
        assert stats.avg_inference_time_ms == 20.0

    def test_error_rate_zero(self):
        """Error rate should be 0 when no requests."""
        from src.ml.runtime.client import WorkerStats
        
        stats = WorkerStats()
        assert stats.error_rate == 0.0

    def test_error_rate_calculation(self):
        """Error rate calculation."""
        from src.ml.runtime.client import WorkerStats
        
        stats = WorkerStats()
        stats.requests_total = 100
        stats.requests_failed = 10
        assert stats.error_rate == 0.1


class TestAsyncGeneratorResult:
    """Tests for AsyncGeneratorResult."""

    def test_result_with_candidate(self):
        """Result with candidate should have no error."""
        from src.signals.generator.async_generator import AsyncGeneratorResult
        
        result = AsyncGeneratorResult(
            candidate=MagicMock(),
            inference_time_ms=50.0,
        )
        assert result.candidate is not None
        assert result.error is None
        assert result.inference_time_ms == 50.0

    def test_result_with_error(self):
        """Result with error should have no candidate."""
        from src.signals.generator.async_generator import AsyncGeneratorResult
        
        result = AsyncGeneratorResult(
            candidate=None,
            error="Worker not available",
        )
        assert result.candidate is None
        assert result.error == "Worker not available"


class TestModelRegistryService:
    """Tests for ModelRegistryService."""

    @pytest.mark.asyncio
    async def test_register_model_request_dto(self):
        """Test RegisterModelRequest DTO."""
        from src.app.services.model_registry import RegisterModelRequest
        
        request = RegisterModelRequest(
            version="v1.0",
            model_type="lightgbm",
            artifact_path="/path/to/model.joblib",
            metrics={"accuracy": 0.85},
            set_active=True,
        )
        
        assert request.version == "v1.0"
        assert request.model_type == "lightgbm"
        assert request.set_active is True

    @pytest.mark.asyncio
    async def test_model_version_dto(self):
        """Test ModelVersionDTO."""
        from datetime import datetime, UTC
        from src.app.services.model_registry import ModelVersionDTO
        
        now = datetime.now(UTC)
        dto = ModelVersionDTO(
            version="v1.0",
            model_type="lightgbm",
            artifact_path="/path/to/model.joblib",
            metrics={"accuracy": 0.85},
            train_params=None,
            train_start=None,
            train_end=None,
            is_active=True,
            created_at=now,
        )
        
        assert dto.version == "v1.0"
        assert dto.is_active is True


class TestMLHealthCheckTask:
    """Tests for ML health check task."""

    @pytest.mark.asyncio
    async def test_health_check_no_client(self):
        """Health check should handle missing client."""
        from src.app.tasks.ml_health_check import ml_health_check_task
        
        with patch('src.app.tasks.ml_health_check.get_ml_worker_client', return_value=None):
            with patch('src.app.tasks.ml_health_check.get_metrics_collector') as mock_metrics:
                mock_collector = MagicMock()
                mock_metrics.return_value = mock_collector
                
                await ml_health_check_task()
                
                # Should update status to not running
                mock_collector.update_ml_worker_status.assert_called_once_with(
                    running=False, degraded=False
                )

    @pytest.mark.asyncio
    async def test_health_check_not_running(self):
        """Health check should handle non-running client."""
        from src.app.tasks.ml_health_check import ml_health_check_task
        
        mock_client = MagicMock()
        mock_client.is_running = False
        mock_client.is_degraded = False
        
        with patch('src.app.tasks.ml_health_check.get_ml_worker_client', return_value=mock_client):
            with patch('src.app.tasks.ml_health_check.get_metrics_collector') as mock_metrics:
                mock_collector = MagicMock()
                mock_metrics.return_value = mock_collector
                
                await ml_health_check_task()
                
                mock_collector.update_ml_worker_status.assert_called()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

