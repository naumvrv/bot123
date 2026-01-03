"""
Model Registry Service.

Provides business logic for managing ML model versions:
- Registering new model versions
- Setting active model
- Querying model version history

This service is the source of truth for model versioning (ERROR-61).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from src.config import get_logger
from src.common.types import JsonObject
from src.storage.database import get_async_session
from src.storage.repositories.model_version_repository import ModelVersionRepository

logger = get_logger(__name__)


@dataclass
class ModelVersionDTO:
    """DTO for model version information."""

    version: str
    model_type: str
    artifact_path: str
    metrics: JsonObject
    train_params: JsonObject | None
    train_start: datetime | None
    train_end: datetime | None
    is_active: bool
    created_at: datetime


@dataclass
class RegisterModelRequest:
    """Request to register a model version."""

    version: str
    model_type: str
    artifact_path: str
    metrics: JsonObject = field(default_factory=dict)
    train_params: JsonObject | None = None
    train_start: datetime | None = None
    train_end: datetime | None = None
    set_active: bool = True


@dataclass
class RegisterModelResponse:
    """Response from registering a model."""

    success: bool
    model_version: ModelVersionDTO | None = None
    created: bool = False
    error: str | None = None


@dataclass
class GetActiveModelRequest:
    """Request to get the active model."""

    pass


@dataclass
class GetActiveModelResponse:
    """Response with active model info."""

    success: bool
    model_version: ModelVersionDTO | None = None
    error: str | None = None


class ModelRegistryService:
    """
    Service for managing ML model versions.

    Provides:
    - Registration of new model versions
    - Setting the active model
    - Querying model version history
    - Integration with Application startup

    This is the source of truth for model versioning.
    """

    async def register_model(
        self, request: RegisterModelRequest
    ) -> RegisterModelResponse:
        """
        Register a model version.

        If the version already exists, updates nothing but can set it as active.
        If set_active=True, deactivates all other versions.

        Args:
            request: Registration request

        Returns:
            Registration response
        """
        try:
            async with get_async_session() as session:
                repo = ModelVersionRepository(session)

                # Get or create the model version
                model_version, created = await repo.get_or_create(
                    version=request.version,
                    model_type=request.model_type,
                    artifact_path=request.artifact_path,
                    metrics=request.metrics,
                    train_params=request.train_params,
                    train_start=request.train_start,
                    train_end=request.train_end,
                )

                # Set as active if requested
                if request.set_active:
                    await repo.set_active(request.version)
                    model_version.is_active = True

                dto = ModelVersionDTO(
                    version=model_version.version,
                    model_type=model_version.model_type,
                    artifact_path=model_version.artifact_path,
                    metrics=model_version.metrics,
                    train_params=model_version.train_params,
                    train_start=model_version.train_start,
                    train_end=model_version.train_end,
                    is_active=model_version.is_active,
                    created_at=model_version.created_at,
                )

                action = "Registered" if created else "Updated"
                logger.info(f"{action} model version: {request.version}")

                return RegisterModelResponse(
                    success=True,
                    model_version=dto,
                    created=created,
                )

        except Exception as e:
            logger.error(f"Error registering model version: {e}", exc_info=True)
            return RegisterModelResponse(
                success=False,
                error=str(e),
            )

    async def get_active_model(
        self, request: GetActiveModelRequest
    ) -> GetActiveModelResponse:
        """
        Get the currently active model version.

        Args:
            request: Request (currently empty)

        Returns:
            Response with active model info
        """
        try:
            async with get_async_session() as session:
                repo = ModelVersionRepository(session)
                model_version = await repo.get_active()

                if model_version is None:
                    return GetActiveModelResponse(
                        success=True,
                        model_version=None,
                    )

                dto = ModelVersionDTO(
                    version=model_version.version,
                    model_type=model_version.model_type,
                    artifact_path=model_version.artifact_path,
                    metrics=model_version.metrics,
                    train_params=model_version.train_params,
                    train_start=model_version.train_start,
                    train_end=model_version.train_end,
                    is_active=model_version.is_active,
                    created_at=model_version.created_at,
                )

                return GetActiveModelResponse(
                    success=True,
                    model_version=dto,
                )

        except Exception as e:
            logger.error(f"Error getting active model: {e}", exc_info=True)
            return GetActiveModelResponse(
                success=False,
                error=str(e),
            )

    async def set_active_model(self, version: str) -> bool:
        """
        Set a model version as active.

        Args:
            version: Version string to activate

        Returns:
            True if successful
        """
        try:
            async with get_async_session() as session:
                repo = ModelVersionRepository(session)
                result = await repo.set_active(version)
                return result is not None

        except Exception as e:
            logger.error(f"Error setting active model: {e}", exc_info=True)
            return False

    async def get_all_versions(self, limit: int = 20) -> list[ModelVersionDTO]:
        """
        Get all model versions.

        Args:
            limit: Maximum number of versions to return

        Returns:
            List of model version DTOs
        """
        try:
            async with get_async_session() as session:
                repo = ModelVersionRepository(session)
                versions = await repo.get_all(limit=limit)

                return [
                    ModelVersionDTO(
                        version=v.version,
                        model_type=v.model_type,
                        artifact_path=v.artifact_path,
                        metrics=v.metrics,
                        train_params=v.train_params,
                        train_start=v.train_start,
                        train_end=v.train_end,
                        is_active=v.is_active,
                        created_at=v.created_at,
                    )
                    for v in versions
                ]

        except Exception as e:
            logger.error(f"Error getting model versions: {e}", exc_info=True)
            return []


async def register_model_on_startup(model_path: Path, model_version: str) -> bool:
    """
    Helper function to register model during application startup.

    Extracts model type from filename and registers with the registry.

    Args:
        model_path: Path to model file
        model_version: Version string from model

    Returns:
        True if registration successful
    """
    # Determine model type from filename
    model_type = "unknown"
    filename = model_path.stem.lower()
    if "lightgbm" in filename:
        model_type = "lightgbm"
    elif "random_forest" in filename or "rf_" in filename:
        model_type = "random_forest"
    elif "hybrid" in filename:
        model_type = "hybrid"

    # Register with the service
    service = ModelRegistryService()
    request = RegisterModelRequest(
        version=model_version,
        model_type=model_type,
        artifact_path=str(model_path),
        metrics={},  # Metrics can be populated later
        set_active=True,
    )

    response = await service.register_model(request)
    return response.success

