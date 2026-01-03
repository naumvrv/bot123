"""
Input validation for ML predictions.

Provides strict validation of input features before inference to prevent
garbage-in-garbage-out scenarios. Used both in client (before sending to worker)
and in worker (before inference).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

from src.config import get_logger
from src.config.constants import MODEL_FEATURES_COUNT, TIMEFRAME_ID_MAP

logger = get_logger(__name__)


@dataclass
class ValidationResult:
    """Result of input validation."""

    is_valid: bool
    errors: list[str]
    warnings: list[str]

    @classmethod
    def valid(cls, warnings: list[str] | None = None) -> ValidationResult:
        """Create a valid result."""
        return cls(is_valid=True, errors=[], warnings=warnings or [])

    @classmethod
    def invalid(cls, errors: list[str], warnings: list[str] | None = None) -> ValidationResult:
        """Create an invalid result."""
        return cls(is_valid=False, errors=errors, warnings=warnings or [])


class InputValidator:
    """
    Validator for ML prediction inputs.

    Validates:
    - Feature array shape and dtype
    - Feature values (no NaN, Inf, extreme values)
    - Symbol format
    - Timeframe format
    - Context values (regime, symbol group)
    """

    # Valid symbol pattern (e.g., "BTC/USDT", "ETH/USDT:USDT")
    SYMBOL_PATTERN = re.compile(r"^[A-Z0-9]+/[A-Z0-9]+(:?[A-Z0-9]*)?$")

    # Valid timeframes
    VALID_TIMEFRAMES = {"1m", "5m", "15m", "1h", "4h", "1d"}

    # Feature value bounds (reasonable ranges)
    FEATURE_MIN = -1e6
    FEATURE_MAX = 1e6

    def __init__(self, feature_count: int = MODEL_FEATURES_COUNT) -> None:
        """
        Initialize validator.

        Args:
            feature_count: Expected number of features
        """
        self.feature_count = feature_count

    def validate_features(self, features: list[float] | np.ndarray) -> ValidationResult:
        """
        Validate feature array.

        Args:
            features: Feature values (list or numpy array)

        Returns:
            ValidationResult
        """
        errors = []
        warnings = []

        # Check if empty
        if features is None or len(features) == 0:
            return ValidationResult.invalid(["Features array is empty"])

        # Convert to numpy if needed
        if isinstance(features, list):
            try:
                arr = np.array(features, dtype=np.float64)
            except (ValueError, TypeError) as e:
                return ValidationResult.invalid([f"Cannot convert features to float array: {e}"])
        else:
            arr = features

        # Check shape
        if len(arr) != self.feature_count:
            errors.append(
                f"Expected {self.feature_count} features, got {len(arr)}"
            )

        # Check for NaN
        nan_count = np.isnan(arr).sum()
        if nan_count > 0:
            errors.append(f"Features contain {nan_count} NaN values")

        # Check for Inf
        inf_count = np.isinf(arr).sum()
        if inf_count > 0:
            errors.append(f"Features contain {inf_count} Inf values")

        # Check for extreme values
        if np.isfinite(arr).all():
            min_val, max_val = arr.min(), arr.max()
            if min_val < self.FEATURE_MIN or max_val > self.FEATURE_MAX:
                warnings.append(
                    f"Features have extreme values: min={min_val:.2e}, max={max_val:.2e}"
                )

        if errors:
            return ValidationResult.invalid(errors, warnings)
        return ValidationResult.valid(warnings)

    def validate_symbol(self, symbol: str | None) -> ValidationResult:
        """
        Validate symbol format.

        Args:
            symbol: Trading pair symbol

        Returns:
            ValidationResult
        """
        if symbol is None:
            return ValidationResult.valid()  # Optional field

        if not isinstance(symbol, str):
            return ValidationResult.invalid(["Symbol must be a string"])

        if len(symbol) > 50:
            return ValidationResult.invalid(["Symbol too long (max 50 chars)"])

        if not self.SYMBOL_PATTERN.match(symbol):
            return ValidationResult.invalid(
                [f"Invalid symbol format: {symbol}. Expected format: 'BASE/QUOTE'"]
            )

        return ValidationResult.valid()

    def validate_timeframe(self, timeframe: str | None) -> ValidationResult:
        """
        Validate timeframe format.

        Args:
            timeframe: Timeframe string

        Returns:
            ValidationResult
        """
        if timeframe is None:
            return ValidationResult.valid()  # Optional field

        if not isinstance(timeframe, str):
            return ValidationResult.invalid(["Timeframe must be a string"])

        if timeframe not in self.VALID_TIMEFRAMES:
            return ValidationResult.invalid(
                [f"Invalid timeframe: {timeframe}. Valid: {self.VALID_TIMEFRAMES}"]
            )

        return ValidationResult.valid()

    def validate_regime_trend(self, regime_trend: int | None) -> ValidationResult:
        """
        Validate regime trend value.

        Args:
            regime_trend: Trend value (-1, 0, 1)

        Returns:
            ValidationResult
        """
        if regime_trend is None:
            return ValidationResult.valid()  # Optional field

        if not isinstance(regime_trend, int):
            return ValidationResult.invalid(["Regime trend must be an integer"])

        if regime_trend not in (-1, 0, 1):
            return ValidationResult.invalid(
                [f"Invalid regime trend: {regime_trend}. Valid: -1, 0, 1"]
            )

        return ValidationResult.valid()

    def validate_regime_volatility(self, regime_volatility: int | None) -> ValidationResult:
        """
        Validate regime volatility value.

        Args:
            regime_volatility: Volatility value (-1, 0, 1)

        Returns:
            ValidationResult
        """
        if regime_volatility is None:
            return ValidationResult.valid()  # Optional field

        if not isinstance(regime_volatility, int):
            return ValidationResult.invalid(["Regime volatility must be an integer"])

        if regime_volatility not in (-1, 0, 1):
            return ValidationResult.invalid(
                [f"Invalid regime volatility: {regime_volatility}. Valid: -1, 0, 1"]
            )

        return ValidationResult.valid()

    def validate_symbol_group(self, symbol_group: int | None) -> ValidationResult:
        """
        Validate symbol group value.

        Args:
            symbol_group: Symbol group (0=BTC, 1=ETH, 2=MAJOR_ALT, 3=ALT)

        Returns:
            ValidationResult
        """
        if symbol_group is None:
            return ValidationResult.valid()  # Optional field

        if not isinstance(symbol_group, int):
            return ValidationResult.invalid(["Symbol group must be an integer"])

        if symbol_group not in (0, 1, 2, 3):
            return ValidationResult.invalid(
                [f"Invalid symbol group: {symbol_group}. Valid: 0-3"]
            )

        return ValidationResult.valid()

    def validate_all(
        self,
        features: list[float] | np.ndarray,
        symbol: str | None = None,
        timeframe: str | None = None,
        regime_trend: int | None = None,
        regime_volatility: int | None = None,
        symbol_group: int | None = None,
    ) -> ValidationResult:
        """
        Validate all input fields.

        Args:
            features: Feature array
            symbol: Symbol (optional)
            timeframe: Timeframe (optional)
            regime_trend: Regime trend (optional)
            regime_volatility: Regime volatility (optional)
            symbol_group: Symbol group (optional)

        Returns:
            Combined ValidationResult
        """
        all_errors = []
        all_warnings = []

        # Validate features (required)
        result = self.validate_features(features)
        all_errors.extend(result.errors)
        all_warnings.extend(result.warnings)

        # Validate optional fields
        for name, value, validator in [
            ("symbol", symbol, self.validate_symbol),
            ("timeframe", timeframe, self.validate_timeframe),
            ("regime_trend", regime_trend, self.validate_regime_trend),
            ("regime_volatility", regime_volatility, self.validate_regime_volatility),
            ("symbol_group", symbol_group, self.validate_symbol_group),
        ]:
            result = validator(value)
            all_errors.extend(result.errors)
            all_warnings.extend(result.warnings)

        if all_errors:
            return ValidationResult.invalid(all_errors, all_warnings)
        return ValidationResult.valid(all_warnings)


# Global validator instance
_validator: InputValidator | None = None


def get_input_validator() -> InputValidator:
    """Get singleton input validator."""
    global _validator
    if _validator is None:
        _validator = InputValidator()
    return _validator


def validate_inference_request(
    features: list[float],
    symbol: str | None = None,
    timeframe: str | None = None,
    regime_trend: int | None = None,
    regime_volatility: int | None = None,
    symbol_group: int | None = None,
) -> ValidationResult:
    """
    Convenience function to validate inference request.

    Args:
        features: Feature array
        symbol: Symbol (optional)
        timeframe: Timeframe (optional)
        regime_trend: Regime trend (optional)
        regime_volatility: Regime volatility (optional)
        symbol_group: Symbol group (optional)

    Returns:
        ValidationResult
    """
    validator = get_input_validator()
    return validator.validate_all(
        features=features,
        symbol=symbol,
        timeframe=timeframe,
        regime_trend=regime_trend,
        regime_volatility=regime_volatility,
        symbol_group=symbol_group,
    )

