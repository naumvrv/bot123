"""
IPC Protocol for ML Worker.

Defines message types for communication between main process and ML worker.
Uses newline-delimited JSON for simplicity and no external dependencies.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any


class MessageType(str, Enum):
    """Types of IPC messages."""

    # Requests (main → worker)
    PING = "ping"
    INFERENCE = "inference"
    SHUTDOWN = "shutdown"

    # Responses (worker → main)
    PONG = "pong"
    INFERENCE_RESULT = "inference_result"
    ERROR = "error"
    READY = "ready"


class WorkerStatus(str, Enum):
    """Worker process status."""

    STARTING = "starting"
    READY = "ready"
    BUSY = "busy"
    STOPPING = "stopping"
    STOPPED = "stopped"
    ERROR = "error"


@dataclass
class PingRequest:
    """Ping request to check worker health."""

    type: str = field(default=MessageType.PING.value, init=False)
    request_id: str = ""

    def to_json(self) -> str:
        """Serialize to JSON string."""
        return json.dumps(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PingRequest:
        """Create from dictionary."""
        return cls(request_id=data.get("request_id", ""))


@dataclass
class PingResponse:
    """Ping response from worker."""

    type: str = field(default=MessageType.PONG.value, init=False)
    request_id: str = ""
    status: str = WorkerStatus.READY.value
    model_version: str | None = None
    uptime_seconds: float = 0.0

    def to_json(self) -> str:
        """Serialize to JSON string."""
        return json.dumps(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PingResponse:
        """Create from dictionary."""
        return cls(
            request_id=data.get("request_id", ""),
            status=data.get("status", WorkerStatus.READY.value),
            model_version=data.get("model_version"),
            uptime_seconds=data.get("uptime_seconds", 0.0),
        )


@dataclass
class InferenceRequest:
    """Request for ML inference."""

    type: str = field(default=MessageType.INFERENCE.value, init=False)
    request_id: str = ""

    # Features as list (will be converted to numpy array in worker)
    features: list[float] = field(default_factory=list)

    # Context for adaptive thresholds
    symbol: str | None = None
    timeframe: str | None = None
    regime_trend: int | None = None
    regime_volatility: int | None = None
    symbol_group: int | None = None
    use_adaptive: bool = True

    def to_json(self) -> str:
        """Serialize to JSON string."""
        return json.dumps(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> InferenceRequest:
        """Create from dictionary."""
        return cls(
            request_id=data.get("request_id", ""),
            features=data.get("features", []),
            symbol=data.get("symbol"),
            timeframe=data.get("timeframe"),
            regime_trend=data.get("regime_trend"),
            regime_volatility=data.get("regime_volatility"),
            symbol_group=data.get("symbol_group"),
            use_adaptive=data.get("use_adaptive", True),
        )


@dataclass
class InferenceResponse:
    """Response from ML inference."""

    type: str = field(default=MessageType.INFERENCE_RESULT.value, init=False)
    request_id: str = ""
    success: bool = True
    error: str | None = None

    # Prediction results (from MLDecision)
    direction: str | None = None  # BUY, SELL, HOLD, NO_TRADE
    confidence: float | None = None
    adjusted_confidence: float | None = None
    threshold_used: float | None = None
    decision_score: float | None = None
    risk_level: float | None = None
    expected_win_rate: float | None = None
    expected_move: float | None = None
    probabilities: dict[str, float] = field(default_factory=dict)
    model_version: str | None = None

    # Timing
    inference_time_ms: float = 0.0

    def to_json(self) -> str:
        """Serialize to JSON string."""
        return json.dumps(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> InferenceResponse:
        """Create from dictionary."""
        return cls(
            request_id=data.get("request_id", ""),
            success=data.get("success", True),
            error=data.get("error"),
            direction=data.get("direction"),
            confidence=data.get("confidence"),
            adjusted_confidence=data.get("adjusted_confidence"),
            threshold_used=data.get("threshold_used"),
            decision_score=data.get("decision_score"),
            risk_level=data.get("risk_level"),
            expected_win_rate=data.get("expected_win_rate"),
            expected_move=data.get("expected_move"),
            probabilities=data.get("probabilities", {}),
            model_version=data.get("model_version"),
            inference_time_ms=data.get("inference_time_ms", 0.0),
        )

    @classmethod
    def error_response(cls, request_id: str, error: str) -> InferenceResponse:
        """Create error response."""
        return cls(
            request_id=request_id,
            success=False,
            error=error,
        )


@dataclass
class ShutdownRequest:
    """Request worker to shutdown gracefully."""

    type: str = field(default=MessageType.SHUTDOWN.value, init=False)
    request_id: str = ""

    def to_json(self) -> str:
        """Serialize to JSON string."""
        return json.dumps(asdict(self))


@dataclass
class ErrorResponse:
    """Generic error response from worker."""

    type: str = field(default=MessageType.ERROR.value, init=False)
    request_id: str = ""
    error: str = ""

    def to_json(self) -> str:
        """Serialize to JSON string."""
        return json.dumps(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ErrorResponse:
        """Create from dictionary."""
        return cls(
            request_id=data.get("request_id", ""),
            error=data.get("error", "Unknown error"),
        )


@dataclass
class ReadyMessage:
    """Worker ready notification (sent on startup)."""

    type: str = field(default=MessageType.READY.value, init=False)
    model_version: str | None = None
    model_loaded: bool = False

    def to_json(self) -> str:
        """Serialize to JSON string."""
        return json.dumps(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ReadyMessage:
        """Create from dictionary."""
        return cls(
            model_version=data.get("model_version"),
            model_loaded=data.get("model_loaded", False),
        )


def parse_message(json_line: str) -> dict[str, Any]:
    """
    Parse JSON message from worker.

    Args:
        json_line: JSON string (single line)

    Returns:
        Parsed dictionary

    Raises:
        json.JSONDecodeError: If invalid JSON
    """
    return json.loads(json_line.strip())


def get_message_type(data: dict[str, Any]) -> MessageType | None:
    """
    Get message type from parsed message.

    Args:
        data: Parsed message dictionary

    Returns:
        MessageType or None if invalid
    """
    type_str = data.get("type")
    if type_str is None:
        return None
    try:
        return MessageType(type_str)
    except ValueError:
        return None

