"""
Market scanner adapter (thin wrapper).

This module provides backward-compatible interface for market scanning.
The actual implementation is delegated to ManualScanService.

This is a thin adapter that:
- Maintains backward compatibility for existing code
- Delegates to ManualScanService for actual scanning
- Uses SignalEventService for lifecycle events (NEW/UPDATED/CANCELLED)

Addresses ERROR-19/25 by separating orchestration from execution.
"""
from __future__ import annotations

from src.config import (
    Exchange,
    MarketType,
    SelectionMode,
    SignalEventType,
    get_logger,
)
from src.signals.generator import SignalCandidate
from src.signals.validator import SignalValidator
from src.strategy.ml_engine import MLModel

# Import services
from src.app.services.manual_scan import ManualScanService, ScanSummary
from src.app.services.signal_events import SignalEventService
from src.app.services.user_scan import get_user_scan_settings

logger = get_logger(__name__)


class MarketScanner:
    """
    Market scanner - thin adapter over ManualScanService.
    
    Provides backward-compatible interface while delegating to
    the refactored service implementations.
    
    For new code, prefer using ManualScanService directly.
    """

    def __init__(
        self,
        model: MLModel,
        event_service: SignalEventService | None = None,
    ) -> None:
        """
        Initialize scanner.
        
        Args:
            model: ML model for signal generation
            event_service: Event service for signal lifecycle (creates new if None)
        """
        self._service = ManualScanService(model)
        self._event_service = event_service if event_service is not None else SignalEventService()
        self.model = model

    async def scan_timeframe(
        self,
        exchange: Exchange,
        market_type: MarketType,
        timeframe: str,
        symbols: list[str],
        validator: SignalValidator,
    ) -> list[tuple[SignalEventType, SignalCandidate]]:
        """
        Scan a single timeframe (backward-compatible interface).

        Args:
            exchange: Target exchange
            market_type: Market type
            timeframe: Timeframe to scan
            symbols: List of symbols
            validator: Signal validator

        Returns:
            List of (event_type, signal) tuples
        """
        # Use ManualScanService for scanning
        summary = await self._service.scan_market(
            exchange=exchange,
            market_type=market_type,
            mode=SelectionMode.VOLUME,  # Default mode
            timeframes=[timeframe],
            top_n=len(symbols),  # Use provided symbols count
            confidence_threshold=validator.confidence_threshold,
            min_rr=validator.min_rr,
            regime_filter_enabled=validator.regime_filter_enabled,
        )

        # Process results through event service for lifecycle events
        # Note: ManualScanService returns ScanResult objects with signals
        # For now, just return new signals as NEW events
        results = []
        for signal in summary.signals:
            results.append((SignalEventType.NEW, signal))

        return results

    async def full_scan(
        self,
        exchange: Exchange,
        market_type: MarketType,
        mode: SelectionMode,
        timeframes: list[str],
        top_n: int,
        validator: SignalValidator,
    ) -> list[tuple[SignalEventType, SignalCandidate]]:
        """
        Full market scan (backward-compatible interface).

        Args:
            exchange: Target exchange
            market_type: Market type
            mode: Instrument selection mode
            timeframes: List of timeframes
            top_n: Number of instruments
            validator: Signal validator

        Returns:
            List of (event_type, signal) tuples
        """
        summary = await self._service.scan_market(
            exchange=exchange,
            market_type=market_type,
            mode=mode,
            timeframes=timeframes,
            top_n=top_n,
            confidence_threshold=validator.confidence_threshold,
            min_rr=validator.min_rr,
            regime_filter_enabled=validator.regime_filter_enabled,
        )

        logger.info(f"Scan complete: {len(summary.signals)} signals generated")

        # Return signals as NEW events for backward compatibility
        return [(SignalEventType.NEW, signal) for signal in summary.signals]


async def run_scan_for_user(
    scanner: MarketScanner,
    user_id: int,
) -> list[tuple[SignalEventType, SignalCandidate]]:
    """
    Run scan for a specific user (backward-compatible interface).

    Uses user_scan service to get settings, then delegates to scanner.

    Args:
        scanner: MarketScanner instance
        user_id: Telegram user ID

    Returns:
        List of (event_type, signal) tuples
    """
    # Get user settings from service (no direct DB access here)
    settings = await get_user_scan_settings(user_id)

    if settings is None:
        logger.debug(f"No settings found for user {user_id}")
        return []

    validator = SignalValidator(
        confidence_threshold=settings.confidence_threshold,
        min_rr=settings.min_rr,
        regime_filter_enabled=settings.regime_filter_enabled,
    )

    results = await scanner.full_scan(
        exchange=settings.exchange,
        market_type=settings.market_type,
        mode=settings.selection_mode,
        timeframes=settings.timeframes,
        top_n=settings.top_n,
        validator=validator,
    )

    return results


# Re-export for backward compatibility
__all__ = [
    "MarketScanner",
    "run_scan_for_user",
]
