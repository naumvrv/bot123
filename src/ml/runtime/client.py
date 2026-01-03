"""
Async ML Worker Client.

Communicates with ML worker process via stdin/stdout JSON protocol.
Provides timeout enforcement, automatic restarts, and metrics collection.
"""
from __future__ import annotations

import asyncio
import json
import sys
import time
import uuid
from asyncio.subprocess import Process
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, UTC
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

from src.config import get_logger
from src.config.constants import (
    ML_INFERENCE_TIMEOUT_S,
    ML_WORKER_DEGRADED_AFTER_N_ERRORS,
    ML_WORKER_MAX_CONCURRENT_REQUESTS,
    ML_WORKER_MAX_RESTARTS_PER_MIN,
    ML_WORKER_PING_TIMEOUT_S,
    ML_WORKER_RESTART_COOLDOWN_S,
    ML_WORKER_SHUTDOWN_TIMEOUT_S,
    ML_WORKER_STARTUP_TIMEOUT_S,
)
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
    from src.ml.contracts.inputs import PredictionInput
    from src.ml.contracts.outputs import PredictionResult

logger = get_logger(__name__)


@dataclass
class WorkerStats:
    """Statistics about worker health and performance."""

    requests_total: int = 0
    requests_success: int = 0
    requests_failed: int = 0
    requests_timeout: int = 0
    consecutive_errors: int = 0
    restarts_count: int = 0
    last_restart_time: float | None = None
    restart_times: deque = field(default_factory=lambda: deque(maxlen=10))
    inference_times_ms: deque = field(default_factory=lambda: deque(maxlen=100))

    @property
    def avg_inference_time_ms(self) -> float:
        """Average inference time in milliseconds."""
        if not self.inference_times_ms:
            return 0.0
        return sum(self.inference_times_ms) / len(self.inference_times_ms)

    @property
    def error_rate(self) -> float:
        """Error rate (0.0 - 1.0)."""
        if self.requests_total == 0:
            return 0.0
        return self.requests_failed / self.requests_total

    @property
    def restarts_per_minute(self) -> float:
        """Calculate restarts in the last minute."""
        if not self.restart_times:
            return 0.0
        now = time.monotonic()
        recent = [t for t in self.restart_times if now - t < 60.0]
        return len(recent)


class MLWorkerClient:
    """
    Async client for ML Worker process.

    Features:
    - Automatic worker process management (start/stop/restart)
    - Request timeout enforcement via asyncio.wait_for
    - Concurrency limiting via semaphore
    - Health monitoring and automatic degradation
    - Metrics collection for monitoring

    Usage:
        client = MLWorkerClient(model_path="/path/to/model.joblib")
        await client.start()
        
        response = await client.predict(request)
        
        await client.stop()
    """

    def __init__(
        self,
        model_path: str | Path,
        on_degraded: Callable[[], None] | None = None,
        on_recovered: Callable[[], None] | None = None,
    ) -> None:
        """
        Initialize client.

        Args:
            model_path: Path to model file for worker
            on_degraded: Callback when entering DEGRADED state
            on_recovered: Callback when recovering from DEGRADED state
        """
        self._model_path = Path(model_path)
        self._on_degraded = on_degraded
        self._on_recovered = on_recovered

        # Process management
        self._process: Process | None = None
        self._reader_task: asyncio.Task | None = None
        self._pending_requests: dict[str, asyncio.Future] = {}

        # Concurrency control
        self._semaphore = asyncio.Semaphore(ML_WORKER_MAX_CONCURRENT_REQUESTS)
        self._lock = asyncio.Lock()

        # State
        self._is_running = False
        self._is_degraded = False
        self._model_version: str | None = None
        self._stats = WorkerStats()

    @property
    def is_running(self) -> bool:
        """Check if client is running."""
        return self._is_running and self._process is not None

    @property
    def is_degraded(self) -> bool:
        """Check if in degraded mode."""
        return self._is_degraded

    @property
    def model_version(self) -> str | None:
        """Get loaded model version."""
        return self._model_version

    @property
    def stats(self) -> WorkerStats:
        """Get worker statistics."""
        return self._stats

    async def start(self) -> bool:
        """
        Start worker process.

        Returns:
            True if started successfully
        """
        async with self._lock:
            if self._is_running:
                logger.warning("Worker already running")
                return True

            return await self._start_worker()

    async def _start_worker(self) -> bool:
        """
        Internal: Start worker process.

        Returns:
            True if started successfully
        """
        logger.info(f"Starting ML worker with model: {self._model_path}")

        try:
            # Start subprocess
            python_path = sys.executable
            worker_module = "src.ml.runtime.worker"

            self._process = await asyncio.create_subprocess_exec(
                python_path,
                "-m",
                worker_module,
                "--model-path",
                str(self._model_path),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            # Start stderr reader (for logging)
            asyncio.create_task(self._read_stderr())

            # Wait for READY message
            try:
                ready = await asyncio.wait_for(
                    self._read_ready_message(),
                    timeout=ML_WORKER_STARTUP_TIMEOUT_S,
                )

                if ready.model_loaded:
                    self._model_version = ready.model_version
                    logger.info(f"Worker ready, model version: {self._model_version}")
                else:
                    logger.warning("Worker started but model not loaded")

            except asyncio.TimeoutError:
                logger.error("Worker startup timeout")
                await self._kill_worker()
                return False

            # Start response reader
            self._reader_task = asyncio.create_task(self._read_responses())
            self._is_running = True

            # If we were degraded, try to recover
            if self._is_degraded:
                self._is_degraded = False
                self._stats.consecutive_errors = 0
                if self._on_recovered:
                    self._on_recovered()

            return True

        except Exception as e:
            logger.error(f"Failed to start worker: {e}", exc_info=True)
            await self._kill_worker()
            return False

    async def _read_ready_message(self) -> ReadyMessage:
        """Read READY message from worker."""
        if self._process is None or self._process.stdout is None:
            raise RuntimeError("Process not started")

        line = await self._process.stdout.readline()
        if not line:
            raise RuntimeError("Worker closed stdout before READY")

        data = parse_message(line.decode())
        msg_type = get_message_type(data)

        if msg_type != MessageType.READY:
            raise RuntimeError(f"Expected READY, got {msg_type}")

        return ReadyMessage.from_dict(data)

    async def _read_stderr(self) -> None:
        """Read and log stderr from worker."""
        if self._process is None or self._process.stderr is None:
            return

        try:
            while True:
                line = await self._process.stderr.readline()
                if not line:
                    break
                logger.debug(f"[ML_WORKER] {line.decode().strip()}")
        except Exception:
            pass

    async def _read_responses(self) -> None:
        """Read responses from worker stdout."""
        if self._process is None or self._process.stdout is None:
            return

        try:
            while self._is_running:
                line = await self._process.stdout.readline()
                if not line:
                    # Worker closed stdout
                    logger.warning("Worker stdout closed")
                    break

                try:
                    data = parse_message(line.decode())
                    request_id = data.get("request_id", "")

                    if request_id and request_id in self._pending_requests:
                        future = self._pending_requests.pop(request_id)
                        if not future.done():
                            future.set_result(data)
                    else:
                        logger.debug(f"Received unmatched response: {data.get('type')}")

                except json.JSONDecodeError as e:
                    logger.error(f"Invalid JSON from worker: {e}")

        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error(f"Error reading responses: {e}", exc_info=True)

        # Worker died unexpectedly
        if self._is_running:
            logger.error("Worker process terminated unexpectedly")
            await self._handle_worker_failure()

    async def stop(self) -> None:
        """Stop worker process gracefully."""
        async with self._lock:
            if not self._is_running:
                return

            logger.info("Stopping ML worker...")
            self._is_running = False

            # Send shutdown request
            if self._process and self._process.stdin:
                try:
                    shutdown = ShutdownRequest(request_id=str(uuid.uuid4()))
                    self._process.stdin.write(shutdown.to_json().encode() + b"\n")
                    await self._process.stdin.drain()

                    # Wait for graceful shutdown
                    try:
                        await asyncio.wait_for(
                            self._process.wait(),
                            timeout=ML_WORKER_SHUTDOWN_TIMEOUT_S,
                        )
                    except asyncio.TimeoutError:
                        logger.warning("Worker shutdown timeout, killing")
                        await self._kill_worker()

                except Exception as e:
                    logger.error(f"Error during shutdown: {e}")
                    await self._kill_worker()

            # Cancel reader task
            if self._reader_task and not self._reader_task.done():
                self._reader_task.cancel()
                try:
                    await self._reader_task
                except asyncio.CancelledError:
                    pass

            # Cancel pending requests
            for future in self._pending_requests.values():
                if not future.done():
                    future.set_exception(RuntimeError("Worker stopped"))
            self._pending_requests.clear()

            self._process = None
            logger.info("ML worker stopped")

    async def _kill_worker(self) -> None:
        """Force kill worker process."""
        if self._process:
            try:
                self._process.kill()
                await self._process.wait()
            except Exception:
                pass
            self._process = None

    async def _handle_worker_failure(self) -> None:
        """Handle worker process failure."""
        self._stats.consecutive_errors += 1

        # Check if we should go degraded
        if self._stats.consecutive_errors >= ML_WORKER_DEGRADED_AFTER_N_ERRORS:
            if not self._is_degraded:
                logger.error(
                    f"Worker failed {self._stats.consecutive_errors} times, "
                    "entering DEGRADED mode"
                )
                self._is_degraded = True
                if self._on_degraded:
                    self._on_degraded()
            return

        # Check restart rate
        if self._stats.restarts_per_minute >= ML_WORKER_MAX_RESTARTS_PER_MIN:
            logger.error(
                f"Too many restarts ({self._stats.restarts_per_minute}/min), "
                "entering DEGRADED mode"
            )
            self._is_degraded = True
            if self._on_degraded:
                self._on_degraded()
            return

        # Try to restart
        await self._restart_worker()

    async def _restart_worker(self) -> bool:
        """
        Restart worker process.

        Returns:
            True if restarted successfully
        """
        async with self._lock:
            # Cooldown
            if self._stats.last_restart_time:
                elapsed = time.monotonic() - self._stats.last_restart_time
                if elapsed < ML_WORKER_RESTART_COOLDOWN_S:
                    await asyncio.sleep(ML_WORKER_RESTART_COOLDOWN_S - elapsed)

            logger.info("Restarting ML worker...")
            await self._kill_worker()

            self._stats.restarts_count += 1
            self._stats.last_restart_time = time.monotonic()
            self._stats.restart_times.append(time.monotonic())

            return await self._start_worker()

    async def ping(self) -> PingResponse | None:
        """
        Ping worker to check health.

        Returns:
            PingResponse or None if failed
        """
        if not self.is_running:
            return None

        try:
            request = PingRequest(request_id=str(uuid.uuid4()))
            response_data = await self._send_request(
                request.to_json(),
                request.request_id,
                timeout=ML_WORKER_PING_TIMEOUT_S,
            )

            if response_data:
                return PingResponse.from_dict(response_data)
            return None

        except Exception as e:
            logger.warning(f"Ping failed: {e}")
            return None

    async def predict(self, request: InferenceRequest) -> InferenceResponse:
        """
        Send inference request to worker.

        Args:
            request: Inference request

        Returns:
            Inference response (may contain error)
        """
        self._stats.requests_total += 1

        # Validate request before sending (fail-fast, ERROR-62)
        validation = validate_inference_request(
            features=request.features,
            symbol=request.symbol,
            timeframe=request.timeframe,
            regime_trend=request.regime_trend,
            regime_volatility=request.regime_volatility,
            symbol_group=request.symbol_group,
        )
        if not validation.is_valid:
            self._stats.requests_failed += 1
            error_msg = "; ".join(validation.errors)
            logger.warning(f"Validation failed before sending: {error_msg}")
            return InferenceResponse.error_response(request.request_id, error_msg)

        # Check if degraded
        if self._is_degraded:
            self._stats.requests_failed += 1
            return InferenceResponse.error_response(
                request.request_id, "Worker is in DEGRADED mode"
            )

        # Check if running
        if not self.is_running:
            self._stats.requests_failed += 1
            return InferenceResponse.error_response(
                request.request_id, "Worker is not running"
            )

        # Use semaphore for concurrency control
        async with self._semaphore:
            try:
                start_time = time.monotonic()

                # Generate request ID if not set
                if not request.request_id:
                    request.request_id = str(uuid.uuid4())

                response_data = await self._send_request(
                    request.to_json(),
                    request.request_id,
                    timeout=ML_INFERENCE_TIMEOUT_S,
                )

                if response_data is None:
                    self._stats.requests_failed += 1
                    self._stats.consecutive_errors += 1
                    return InferenceResponse.error_response(
                        request.request_id, "No response from worker"
                    )

                response = InferenceResponse.from_dict(response_data)

                # Update stats
                if response.success:
                    self._stats.requests_success += 1
                    self._stats.consecutive_errors = 0
                    if response.inference_time_ms:
                        self._stats.inference_times_ms.append(response.inference_time_ms)
                else:
                    self._stats.requests_failed += 1
                    self._stats.consecutive_errors += 1

                return response

            except asyncio.TimeoutError:
                self._stats.requests_timeout += 1
                self._stats.requests_failed += 1
                self._stats.consecutive_errors += 1
                logger.warning(
                    f"Inference timeout ({ML_INFERENCE_TIMEOUT_S}s) for {request.request_id}"
                )

                # Check for degradation
                if self._stats.consecutive_errors >= ML_WORKER_DEGRADED_AFTER_N_ERRORS:
                    await self._handle_worker_failure()

                return InferenceResponse.error_response(
                    request.request_id,
                    f"Inference timeout ({ML_INFERENCE_TIMEOUT_S}s)",
                )

            except Exception as e:
                self._stats.requests_failed += 1
                self._stats.consecutive_errors += 1
                logger.error(f"Prediction error: {e}", exc_info=True)
                return InferenceResponse.error_response(request.request_id, str(e))

    async def _send_request(
        self,
        message: str,
        request_id: str,
        timeout: float,
    ) -> dict[str, Any] | None:
        """
        Send request and wait for response.

        Args:
            message: JSON message string
            request_id: Request ID for matching response
            timeout: Timeout in seconds

        Returns:
            Response dict or None
        """
        if self._process is None or self._process.stdin is None:
            return None

        # Create future for response
        future: asyncio.Future = asyncio.get_event_loop().create_future()
        self._pending_requests[request_id] = future

        try:
            # Send request
            self._process.stdin.write(message.encode() + b"\n")
            await self._process.stdin.drain()

            # Wait for response
            return await asyncio.wait_for(future, timeout=timeout)

        finally:
            # Clean up
            self._pending_requests.pop(request_id, None)

    async def predict_from_input(
        self,
        prediction_input: PredictionInput,
    ) -> InferenceResponse:
        """
        Predict from PredictionInput contract.

        Convenience method for using with existing contract types.

        Args:
            prediction_input: Input data

        Returns:
            Inference response
        """
        request = InferenceRequest(
            request_id=str(uuid.uuid4()),
            features=prediction_input.features.tolist(),
            symbol=prediction_input.symbol,
            timeframe=prediction_input.timeframe,
            regime_trend=prediction_input.regime_trend,
            regime_volatility=prediction_input.regime_volatility,
            symbol_group=prediction_input.symbol_group,
            use_adaptive=prediction_input.use_adaptive,
        )
        return await self.predict(request)



