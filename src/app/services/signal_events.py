"""
Signal event service.

Manages signal lifecycle events (NEW, UPDATED, CANCELLED) using
the SignalLifecycleManager.

Addresses ERROR-25 by decoupling event generation from scanning.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from src.config import SignalEventType, get_logger
from src.signals.validator.signal_validator import SignalLifecycleManager, SignalValidator

if TYPE_CHECKING:
    from src.app.services.manual_scan import ScanResult
    from src.signals.generator import SignalCandidate

logger = get_logger(__name__)


class SignalEventService:
    """
    Service for processing scan results into signal events.
    
    Uses SignalLifecycleManager to:
    - Track active signals per (symbol, timeframe)
    - Generate NEW events for new valid signals
    - Generate UPDATED events when signal levels change significantly
    - Generate CANCELLED events when previously valid signals become invalid
    
    This service is isolated from Telegram and DB - it only processes
    scan results and produces events.
    """
    
    def __init__(
        self,
        lifecycle_manager: SignalLifecycleManager | None = None,
        validator: SignalValidator | None = None,
    ) -> None:
        """
        Initialize signal event service.
        
        Args:
            lifecycle_manager: Optional lifecycle manager (creates new if None)
            validator: Optional validator for processing candidates
        """
        self._lifecycle = lifecycle_manager or SignalLifecycleManager()
        self._validator = validator
    
    def process_scan_result(
        self,
        result: "ScanResult",
        validator: SignalValidator | None = None,
    ) -> tuple[SignalEventType | None, "SignalCandidate | None", str | None]:
        """
        Process a single scan result and return any signal event.
        
        Args:
            result: Result from scanning a symbol
            validator: Validator to use (or use service's default)
            
        Returns:
            Tuple of (event_type, signal, reason):
            - (NEW, signal, None) for new valid signals
            - (UPDATED, signal, reason) for updated signals
            - (CANCELLED, signal, reason) for cancelled signals
            - (None, None, None) if no event
        """
        from src.app.services.manual_scan import ScanResultReason
        
        # Use provided validator or service default
        val = validator or self._validator
        if val is None:
            logger.warning("No validator provided to SignalEventService")
            return None, None, None
        
        # If scan produced a candidate (valid or not), process through lifecycle
        if result.signal is not None:
            return self._lifecycle.process_candidate(result.signal, val)
        
        # No candidate means no lifecycle event possible
        return None, None, None
    
    def process_scan_results(
        self,
        results: list["ScanResult"],
        validator: SignalValidator | None = None,
    ) -> list[tuple[SignalEventType, "SignalCandidate"]]:
        """
        Process multiple scan results and return all signal events.
        
        Args:
            results: List of scan results
            validator: Validator to use
            
        Returns:
            List of (event_type, signal) tuples for all events generated
        """
        events = []
        
        for result in results:
            event_type, signal, reason = self.process_scan_result(result, validator)
            
            if event_type is not None and signal is not None:
                events.append((event_type, signal))
                
                # Log the event
                if event_type == SignalEventType.NEW:
                    logger.info(
                        f"New signal: {signal.symbol} {signal.timeframe} "
                        f"{signal.direction.value} (conf={signal.confidence:.0%})"
                    )
                elif event_type == SignalEventType.UPDATED:
                    logger.info(
                        f"Signal updated: {signal.symbol} {signal.timeframe} - {reason}"
                    )
                elif event_type == SignalEventType.CANCELLED:
                    logger.info(
                        f"Signal cancelled: {signal.symbol} {signal.timeframe} - {reason}"
                    )
        
        return events
    
    def get_active_signal(
        self,
        symbol: str,
        timeframe: str,
    ) -> "SignalCandidate | None":
        """Get active signal for a symbol/timeframe."""
        return self._lifecycle.get_active_signal(symbol, timeframe)
    
    def cancel_signal(
        self,
        symbol: str,
        timeframe: str,
        reason: str = "Manual cancellation",
    ) -> "SignalCandidate | None":
        """Manually cancel a signal."""
        return self._lifecycle.cancel_signal(symbol, timeframe, reason)
    
    def clear_old_signals(self, max_age_hours: int = 24) -> int:
        """
        Clear signals older than max_age_hours.
        
        Returns:
            Number of signals cleared
        """
        from datetime import timedelta
        return self._lifecycle.clear_old_signals(timedelta(hours=max_age_hours))
    
    @property
    def active_signals_count(self) -> int:
        """Get count of active signals."""
        return len(self._lifecycle._active_signals)



