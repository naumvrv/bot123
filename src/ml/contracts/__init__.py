"""
ML prediction contracts.
"""
from src.ml.contracts.inputs import PredictionInput
from src.ml.contracts.outputs import PredictionResult
from src.ml.contracts.schemas import Predictor
from src.ml.contracts.validation import (
    InputValidator,
    ValidationResult,
    get_input_validator,
    validate_inference_request,
)


def get_ml_model_predictor():
    """Get MLModelPredictor class (lazy import to avoid circular dependency)."""
    from src.ml.adapters import MLModelPredictor
    return MLModelPredictor


__all__ = [
    "PredictionInput",
    "PredictionResult",
    "Predictor",
    "get_ml_model_predictor",
    # Validation
    "InputValidator",
    "ValidationResult",
    "get_input_validator",
    "validate_inference_request",
]

