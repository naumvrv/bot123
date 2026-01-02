"""
Health checks для мониторинга состояния системы.
"""
from __future__ import annotations

from typing import Any

from src.config import get_logger, get_settings
from src.storage import get_async_session
from src.storage.models import Signal
from sqlalchemy import select, func

logger = get_logger(__name__)


async def check_db_health() -> dict[str, Any]:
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


async def check_model_health(model_path: str | None = None) -> dict[str, Any]:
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


async def check_overall_health() -> dict[str, Any]:
    """
    Проверить общее здоровье системы.
    
    Returns:
        {
            "status": "healthy" | "degraded" | "unhealthy",
            "db": {...},
            "model": {...},
            "timestamp": str
        }
    """
    from datetime import UTC, datetime
    
    db_health = await check_db_health()
    model_health = await check_model_health()
    
    # Определяем общий статус
    if db_health["status"] == "healthy" and model_health["status"] == "healthy":
        overall_status = "healthy"
    elif db_health["status"] == "unhealthy" or model_health["status"] == "unhealthy":
        overall_status = "unhealthy"
    else:
        overall_status = "degraded"
    
    return {
        "status": overall_status,
        "db": db_health,
        "model": model_health,
        "timestamp": datetime.now(UTC).isoformat(),
    }


