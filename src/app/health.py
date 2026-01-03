"""
Health checks для мониторинга состояния системы.

Предоставляет проверки готовности (readiness) и живучести (liveness):
- Application state
- БД доступна и отвечает
- ML модель загружена и работает
- Компоненты (scheduler, notifier) работают

Используется в Docker HEALTHCHECK и k8s probes.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select

from src.app.interfaces import ComponentHealth
from src.app.state import AppState, HealthStatus
from src.config import get_logger, get_settings
from src.common.types import JsonObject
from src.storage import get_async_session
from src.storage.models import Signal

logger = get_logger(__name__)


@dataclass
class ApplicationHealth:
    """Complete application health status."""
    
    state: AppState
    status: HealthStatus
    components: dict[str, "ComponentHealth"]
    timestamp: datetime
    
    def to_dict(self) -> JsonObject:
        """Convert to JSON-serializable dictionary."""
        return {
            "state": self.state.name,
            "status": self.status.value,
            "components": {
                name: {
                    "name": comp.name,
                    "status": comp.status.value,
                    "latency_ms": comp.latency_ms,
                    "details": comp.details,
                    "error": comp.error,
                }
                for name, comp in self.components.items()
            },
            "timestamp": self.timestamp.isoformat(),
        }


async def check_db_health() -> JsonObject:
    """
    Проверить здоровье подключения к БД.
    
    Returns:
        {
            "status": "healthy" | "unhealthy",
            "latency_ms": float,
            "error": str | None
        }
    """
    import time
    from datetime import UTC, datetime
    
    start_time = time.time()
    
    try:
        async with get_async_session() as session:
            # Простой запрос для проверки соединения
            stmt = select(func.count(Signal.id))
            result = await session.execute(stmt)
            count = result.scalar()
            
            latency_ms = (time.time() - start_time) * 1000
            
            return {
                "status": "healthy",
                "latency_ms": round(latency_ms, 2),
                "signals_count": count,
                "error": None,
            }
    except Exception as e:
        latency_ms = (time.time() - start_time) * 1000
        logger.error(f"DB health check failed: {e}", exc_info=True)
        return {
            "status": "unhealthy",
            "latency_ms": round(latency_ms, 2),
            "error": str(e),
        }


async def check_model_health(model_path: str | None = None) -> JsonObject:
    """
    Проверить здоровье ML модели.
    
    Args:
        model_path: путь к модели (опционально)
    
    Returns:
        {
            "status": "healthy" | "unhealthy",
            "model_version": str | None,
            "error": str | None
        }
    """
    from pathlib import Path
    
    try:
        settings = get_settings()
        model_path = model_path or settings.model_path
        model_dir = Path(model_path)
        
        if not model_dir.exists():
            return {
                "status": "unhealthy",
                "model_version": None,
                "error": f"Model directory not found: {model_path}",
            }
        
        # Ищем последнюю модель
        model_files = list(model_dir.glob("*.joblib"))
        if not model_files:
            return {
                "status": "unhealthy",
                "model_version": None,
                "error": "No model files found",
            }
        
        latest_model = max(model_files, key=lambda p: p.stat().st_mtime)
        
        # Пытаемся загрузить модель для проверки
        try:
            from src.strategy.ml_engine import load_model
            model = load_model(latest_model)
            
            return {
                "status": "healthy",
                "model_version": model.version,
                "model_type": model.model_type,
                "model_path": str(latest_model),
                "is_fitted": model.is_fitted,
                "error": None,
            }
        except Exception as e:
            return {
                "status": "unhealthy",
                "model_version": None,
                "error": f"Failed to load model: {e}",
            }
            
    except Exception as e:
        logger.error(f"Model health check failed: {e}", exc_info=True)
        return {
            "status": "unhealthy",
            "model_version": None,
            "error": str(e),
        }


async def check_overall_health() -> JsonObject:
    """
    Проверить общее здоровье системы.
    
    Returns:
        {
            "status": "healthy" | "degraded" | "unhealthy",
            "app_state": str,
            "db": {...},
            "model": {...},
            "components": {...},
            "timestamp": str
        }
    """
    # Check Application state
    app_state = "unknown"
    app_components: dict[str, Any] = {}
    
    try:
        from src.app.main import _global_app
        if _global_app:
            app_state = _global_app.state.name
            app_components = {
                "model_loaded": _global_app.model is not None,
                "bot_running": _global_app.bot_app is not None,
                "scheduler_running": _global_app.scheduler is not None,
                "notifier_running": _global_app.notifier is not None,
            }
    except ImportError:
        pass
    
    # Run health checks
    db_health = await check_db_health()
    model_health = await check_model_health()
    
    # Determine overall status
    if db_health["status"] == "unhealthy":
        overall_status = "unhealthy"
    elif model_health["status"] == "unhealthy":
        # Model can be unhealthy but system can still be degraded (not unhealthy)
        overall_status = "degraded"
    elif db_health["status"] == "healthy" and model_health["status"] == "healthy":
        overall_status = "healthy"
    else:
        overall_status = "degraded"
    
    # Override based on app state
    if app_state == "FAILED":
        overall_status = "unhealthy"
    elif app_state == "STARTING":
        overall_status = "starting"
    elif app_state == "DEGRADED":
        overall_status = "degraded"
    
    return {
        "status": overall_status,
        "app_state": app_state,
        "db": db_health,
        "model": model_health,
        "components": app_components,
        "timestamp": datetime.now(UTC).isoformat(),
    }


async def get_application_health() -> ApplicationHealth:
    """
    Get structured application health.
    
    Returns:
        ApplicationHealth dataclass
    """
    from src.app.interfaces import ComponentHealth
    
    # Get app state
    try:
        from src.app.main import _global_app
        app_state = _global_app.state if _global_app else AppState.FAILED
    except ImportError:
        app_state = AppState.FAILED
    
    # Collect component health
    components: dict[str, ComponentHealth] = {}
    
    # DB health
    db_start = time.time()
    db_result = await check_db_health()
    components["database"] = ComponentHealth(
        name="database",
        status=HealthStatus.HEALTHY if db_result["status"] == "healthy" else HealthStatus.UNHEALTHY,
        latency_ms=(time.time() - db_start) * 1000,
        details={"signals_count": db_result.get("signals_count")},
        error=db_result.get("error"),
    )
    
    # Model health
    model_start = time.time()
    model_result = await check_model_health()
    components["model"] = ComponentHealth(
        name="model",
        status=HealthStatus.HEALTHY if model_result["status"] == "healthy" else HealthStatus.UNHEALTHY,
        latency_ms=(time.time() - model_start) * 1000,
        details={
            "version": model_result.get("model_version"),
            "type": model_result.get("model_type"),
        },
        error=model_result.get("error"),
    )
    
    # Determine overall status
    all_healthy = all(c.status == HealthStatus.HEALTHY for c in components.values())
    any_unhealthy = any(c.status == HealthStatus.UNHEALTHY for c in components.values())
    
    if app_state == AppState.RUNNING and all_healthy:
        overall_status = HealthStatus.HEALTHY
    elif app_state in (AppState.FAILED, AppState.STOPPED) or any_unhealthy:
        overall_status = HealthStatus.UNHEALTHY
    else:
        overall_status = HealthStatus.DEGRADED
    
    return ApplicationHealth(
        state=app_state,
        status=overall_status,
        components=components,
        timestamp=datetime.now(UTC),
    )

