"""
ML Inference Worker Process.

Runs as a separate process, loads the ML model, and handles inference requests
via stdin/stdout JSON protocol. This isolates CPU-heavy ML operations from
the main async event loop.

Usage:
    python -m src.ml.runtime.worker --model-path /path/to/model.joblib
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, UTC
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

# Add project root to path for imports
_project_root = Path(__file__).parent.parent.parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from src.config.constants import MODEL_FEATURES_COUNT
from src.ml.contracts.validation import validate_inference_request
from src.ml.runtime.protocol import (
    ErrorResponse,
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

if TYPE_CHECKING:
    from src.strategy.ml_engine.model import MLModel


class MLWorker:
    """
    ML Inference Worker.

    Handles requests from main process and executes predictions.
    """

    def __init__(self, model_path: str | Path | None = None) -> None:
        """
        Initialize worker.

        Args:
            model_path: Path to model file (.joblib)
        """
        self._model_path = Path(model_path) if model_path else None
        self._model: MLModel | None = None
        self._model_version: str | None = None
        self._start_time = time.monotonic()
        self._status = WorkerStatus.STARTING
        self._running = False

    def _log(self, level: str, message: str) -> None:
        """Log to stderr (stdout is for IPC)."""
        timestamp = datetime.now(UTC).isoformat()
        print(f"[{timestamp}] [{level}] ML_WORKER: {message}", file=sys.stderr)
        sys.stderr.flush()

    def _send(self, message: str) -> None:
        """Send message to main process via stdout."""
        print(message, flush=True)

    def _load_model(self) -> bool:
        """
        Load ML model from file.

        Returns:
            True if loaded successfully
        """
        if self._model_path is None:
            self._log("WARNING", "No model path specified")
            return False

        if not self._model_path.exists():
            self._log("ERROR", f"Model file not found: {self._model_path}")
            return False

        try:
            from src.strategy.ml_engine.model import MLModel

            self._log("INFO", f"Loading model from {self._model_path}")
            self._model = MLModel.load(self._model_path)
            self._model_version = self._model.version
            self._log("INFO", f"Model loaded: version={self._model_version}")
            return True

        except Exception as e:
            self._log("ERROR", f"Failed to load model: {e}")
            return False

    def _validate_request(self, request: InferenceRequest) -> str | None:
        """
        Validate inference request using comprehensive validation.

        Args:
            request: Inference request

        Returns:
            Error message or None if valid
        """
        validation = validate_inference_request(
            features=request.features,
            symbol=request.symbol,
            timeframe=request.timeframe,
            regime_trend=request.regime_trend,
            regime_volatility=request.regime_volatility,
            symbol_group=request.symbol_group,
        )

        if not validation.is_valid:
            return "; ".join(validation.errors)

        # Log warnings (non-fatal)
        for warning in validation.warnings:
            self._log("WARNING", f"Validation warning: {warning}")

        return None

    def _handle_ping(self, request: PingRequest) -> PingResponse:
        """Handle ping request."""
        uptime = time.monotonic() - self._start_time
        return PingResponse(
            request_id=request.request_id,
            status=self._status.value,
            model_version=self._model_version,
            uptime_seconds=uptime,
        )

    def _handle_inference(self, request: InferenceRequest) -> InferenceResponse:
        """
        Handle inference request.

        Args:
            request: Inference request with features

        Returns:
            Inference response with prediction
        """
        start_time = time.monotonic()

        # Check model is loaded
        if self._model is None:
            return InferenceResponse.error_response(
                request.request_id, "Model not loaded"
            )

        # Validate request using comprehensive validation (ERROR-62)
        validation_error = self._validate_request(request)
        if validation_error:
            self._log("WARNING", f"Invalid request: {validation_error}")
            return InferenceResponse.error_response(request.request_id, validation_error)

        try:
            # Convert to numpy array
            features = np.array(request.features, dtype=np.float64)

            # Execute prediction
            decision = self._model.predict_decision(
                features=features,
                symbol=request.symbol,
                timeframe=request.timeframe,
                regime_trend=request.regime_trend,
                regime_volatility=request.regime_volatility,
                symbol_group=request.symbol_group,
                use_adaptive=request.use_adaptive,
            )

            inference_time_ms = (time.monotonic() - start_time) * 1000

            return InferenceResponse(
                request_id=request.request_id,
                success=True,
                direction=decision.direction.value,
                confidence=decision.confidence,
                adjusted_confidence=decision.adjusted_confidence,
                threshold_used=decision.threshold_used,
                decision_score=decision.decision_score,
                risk_level=decision.risk_level,
                expected_win_rate=decision.expected_win_rate,
                expected_move=decision.expected_move,
                probabilities=decision.probabilities,
                model_version=decision.model_version,
                inference_time_ms=inference_time_ms,
            )

        except Exception as e:
            self._log("ERROR", f"Inference error: {e}")
            return InferenceResponse.error_response(
                request.request_id, f"Inference error: {e}"
            )

    def _handle_shutdown(self, request: ShutdownRequest) -> None:
        """Handle shutdown request."""
        self._log("INFO", "Shutdown requested")
        self._running = False
        self._status = WorkerStatus.STOPPING

    def _process_message(self, data: dict) -> str | None:
        """
        Process incoming message.

        Args:
            data: Parsed message data

        Returns:
            Response JSON string or None
        """
        msg_type = get_message_type(data)

        if msg_type == MessageType.PING:
            request = PingRequest.from_dict(data)
            response = self._handle_ping(request)
            return response.to_json()

        elif msg_type == MessageType.INFERENCE:
            request = InferenceRequest.from_dict(data)
            response = self._handle_inference(request)
            return response.to_json()

        elif msg_type == MessageType.SHUTDOWN:
            request = ShutdownRequest()
            request.request_id = data.get("request_id", "")
            self._handle_shutdown(request)
            return None

        else:
            error = ErrorResponse(
                request_id=data.get("request_id", ""),
                error=f"Unknown message type: {data.get('type')}",
            )
            return error.to_json()

    def run(self) -> int:
        """
        Run worker main loop.

        Returns:
            Exit code
        """
        self._log("INFO", "Worker starting...")

        # Load model
        model_loaded = self._load_model()

        # Send ready message
        ready_msg = ReadyMessage(
            model_version=self._model_version,
            model_loaded=model_loaded,
        )
        self._send(ready_msg.to_json())

        if model_loaded:
            self._status = WorkerStatus.READY
            self._log("INFO", "Worker ready")
        else:
            self._status = WorkerStatus.ERROR
            self._log("WARNING", "Worker started without model")

        self._running = True

        # Main loop: read from stdin, process, write to stdout
        while self._running:
            try:
                line = sys.stdin.readline()
                if not line:
                    # EOF - parent closed connection
                    self._log("INFO", "EOF received, exiting")
                    break

                line = line.strip()
                if not line:
                    continue

                # Parse message
                try:
                    data = parse_message(line)
                except json.JSONDecodeError as e:
                    self._log("ERROR", f"Invalid JSON: {e}")
                    error = ErrorResponse(error=f"Invalid JSON: {e}")
                    self._send(error.to_json())
                    continue

                # Process and respond
                response = self._process_message(data)
                if response:
                    self._send(response)

            except KeyboardInterrupt:
                self._log("INFO", "Interrupted")
                break

            except Exception as e:
                self._log("ERROR", f"Unexpected error: {e}")
                error = ErrorResponse(error=str(e))
                self._send(error.to_json())

        self._status = WorkerStatus.STOPPED
        self._log("INFO", "Worker stopped")
        return 0


def main() -> int:
    """Entry point."""
    parser = argparse.ArgumentParser(description="ML Inference Worker")
    parser.add_argument(
        "--model-path",
        type=str,
        help="Path to model file (.joblib)",
    )
    args = parser.parse_args()

    worker = MLWorker(model_path=args.model_path)
    return worker.run()


if __name__ == "__main__":
    sys.exit(main())

