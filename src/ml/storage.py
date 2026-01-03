"""
ML Model storage abstraction.

Provides a protocol for model storage and implementations.
Currently supports file-based storage, can be extended for S3/cloud.
"""
from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from src.config import get_logger

logger = get_logger(__name__)


@runtime_checkable
class ModelStorage(Protocol):
    """Protocol for ML model storage."""
    
    async def load_latest(self) -> Any | None:
        """
        Load the latest model version.
        
        Returns:
            Loaded model or None if no model exists
        """
        ...
    
    async def save(self, model: Any, version: str | None = None) -> str:
        """
        Save model and return version/path.
        
        Args:
            model: Model to save
            version: Optional version string (auto-generated if None)
            
        Returns:
            Version string or path of saved model
        """
        ...
    
    async def list_versions(self) -> list[str]:
        """
        List available model versions.
        
        Returns:
            List of version strings
        """
        ...
    
    async def load_version(self, version: str) -> Any | None:
        """
        Load a specific model version.
        
        Args:
            version: Version string to load
            
        Returns:
            Loaded model or None
        """
        ...
    
    async def delete_version(self, version: str) -> bool:
        """
        Delete a specific model version.
        
        Args:
            version: Version to delete
            
        Returns:
            True if deleted
        """
        ...


class FileModelStorage:
    """
    File-based model storage implementation.
    
    Stores models as .joblib files in a directory.
    """
    
    def __init__(self, base_path: Path | str) -> None:
        """
        Initialize file storage.
        
        Args:
            base_path: Directory to store models
        """
        self._base_path = Path(base_path)
        self._base_path.mkdir(parents=True, exist_ok=True)
    
    async def load_latest(self) -> Any | None:
        """Load the most recent model."""
        import joblib
        
        model_files = list(self._base_path.glob("*.joblib"))
        if not model_files:
            logger.warning(f"No models found in {self._base_path}")
            return None
        
        # Get latest by modification time
        latest = max(model_files, key=lambda p: p.stat().st_mtime)
        logger.info(f"Loading latest model: {latest.name}")
        
        # Run blocking load in executor
        loop = asyncio.get_event_loop()
        model = await loop.run_in_executor(None, joblib.load, latest)
        
        return model
    
    async def save(self, model: Any, version: str | None = None) -> str:
        """Save model to file."""
        import joblib
        
        if version is None:
            version = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        filename = f"model_{version}.joblib"
        path = self._base_path / filename
        
        # Run blocking save in executor
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, joblib.dump, model, path)
        
        logger.info(f"Saved model: {filename}")
        return version
    
    async def list_versions(self) -> list[str]:
        """List all available model versions."""
        model_files = list(self._base_path.glob("*.joblib"))
        versions = []
        
        for f in sorted(model_files, key=lambda p: p.stat().st_mtime, reverse=True):
            # Extract version from filename (model_YYYYMMDD_HHMMSS.joblib)
            name = f.stem
            if name.startswith("model_"):
                versions.append(name[6:])  # Remove "model_" prefix
            else:
                versions.append(name)
        
        return versions
    
    async def load_version(self, version: str) -> Any | None:
        """Load specific model version."""
        import joblib
        
        # Try different filename patterns
        patterns = [
            f"model_{version}.joblib",
            f"{version}.joblib",
        ]
        
        for pattern in patterns:
            path = self._base_path / pattern
            if path.exists():
                loop = asyncio.get_event_loop()
                model = await loop.run_in_executor(None, joblib.load, path)
                return model
        
        logger.warning(f"Model version not found: {version}")
        return None
    
    async def delete_version(self, version: str) -> bool:
        """Delete specific model version."""
        patterns = [
            f"model_{version}.joblib",
            f"{version}.joblib",
        ]
        
        for pattern in patterns:
            path = self._base_path / pattern
            if path.exists():
                path.unlink()
                logger.info(f"Deleted model: {pattern}")
                return True
        
        return False


def get_model_storage(path: Path | str | None = None) -> FileModelStorage:
    """
    Get model storage instance.
    
    Args:
        path: Storage path (uses settings if None)
        
    Returns:
        ModelStorage implementation
    """
    if path is None:
        from src.config import get_settings
        path = get_settings().model_path
    
    return FileModelStorage(path)

