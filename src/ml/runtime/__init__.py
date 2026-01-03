"""
ML Runtime module.

Provides process-based isolation for ML inference to prevent
blocking the main event loop and enable real timeout enforcement.

Components:
- protocol: IPC message definitions (InferenceRequest, InferenceResponse)
- worker: Separate process that loads model and executes predictions
- client: Async client for communicating with worker from main process
"""
from src.ml.runtime.protocol import (
    InferenceRequest,
    InferenceResponse,
    MessageType,
    PingRequest,
    PingResponse,
    ShutdownRequest,
    WorkerStatus,
)
from src.ml.runtime.client import (
    MLWorkerClient,
    WorkerStats,
)

__all__ = [
    # Protocol
    "InferenceRequest",
    "InferenceResponse",
    "MessageType",
    "PingRequest",
    "PingResponse",
    "ShutdownRequest",
    "WorkerStatus",
    # Client
    "MLWorkerClient",
    "WorkerStats",
]
