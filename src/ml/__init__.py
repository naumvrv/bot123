"""
ML contracts, adapters, and storage.
"""
from src.ml.storage import ModelStorage, FileModelStorage, get_model_storage

__all__ = [
    "ModelStorage",
    "FileModelStorage",
    "get_model_storage",
]
