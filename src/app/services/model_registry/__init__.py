"""
Model Registry Service.

Manages ML model version records and tracks the active model.
"""
from src.app.services.model_registry.model_registry_service import (
    ModelRegistryService,
    RegisterModelRequest,
    RegisterModelResponse,
    GetActiveModelRequest,
    GetActiveModelResponse,
    ModelVersionDTO,
)

__all__ = [
    "ModelRegistryService",
    "RegisterModelRequest",
    "RegisterModelResponse",
    "GetActiveModelRequest",
    "GetActiveModelResponse",
    "ModelVersionDTO",
]

