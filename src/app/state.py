"""
Application state management.

Defines lifecycle states for the application and health status enums.
"""
from __future__ import annotations

from enum import Enum, auto


class AppState(Enum):
    """
    Application lifecycle states.
    
    State transitions:
        CREATED -> STARTING -> RUNNING
        RUNNING -> DEGRADED (partial failure)
        RUNNING/DEGRADED -> STOPPING -> STOPPED
        Any -> FAILED (critical error)
    """
    
    CREATED = auto()    # Application instance created, not started
    STARTING = auto()   # Initialization in progress
    RUNNING = auto()    # All components healthy, fully operational
    DEGRADED = auto()   # Some components failed, limited functionality
    STOPPING = auto()   # Graceful shutdown in progress
    STOPPED = auto()    # Clean shutdown complete
    FAILED = auto()     # Critical error, cannot continue


class HealthStatus(Enum):
    """Health status for components."""
    
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"

