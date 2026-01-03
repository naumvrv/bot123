"""
Startup validation for application.

Performs pre-flight checks before starting the bot:
- Database connectivity
- ML model availability
- Required configuration
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from pathlib import Path

from src.config import get_logger, get_settings
from src.storage import get_async_session

logger = get_logger(__name__)


@dataclass
class StartupResult:
    """Result of startup validation."""
    
    success: bool
    db_available: bool = False
    model_loaded: bool = False
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    
    def add_warning(self, message: str) -> None:
        """Add a warning message."""
        self.warnings.append(message)
        logger.warning(f"Startup warning: {message}")
    
    def add_error(self, message: str) -> None:
        """Add an error message."""
        self.errors.append(message)
        logger.error(f"Startup error: {message}")


async def check_database_connectivity(max_retries: int = 3, retry_delay: float = 1.0) -> bool:
    """
    Check if database is accessible.
    
    Args:
        max_retries: Maximum number of connection attempts
        retry_delay: Delay between retries in seconds
        
    Returns:
        True if database is accessible
    """
    from sqlalchemy import text
    
    for attempt in range(1, max_retries + 1):
        try:
            async with get_async_session() as session:
                # Simple connectivity check
                await session.execute(text("SELECT 1"))
                logger.info(f"Database connection successful (attempt {attempt})")
                return True
        except Exception as e:
            logger.warning(f"Database connection attempt {attempt}/{max_retries} failed: {e}")
            if attempt < max_retries:
                await asyncio.sleep(retry_delay * attempt)  # Exponential backoff
    
    return False


def check_model_availability() -> tuple[bool, str | None]:
    """
    Check if ML model is available.
    
    Returns:
        Tuple of (is_available, model_path or None)
    """
    settings = get_settings()
    model_path = Path(settings.model_path)
    
    if not model_path.exists():
        return False, None
    
    model_files = list(model_path.glob("*.joblib"))
    if not model_files:
        return False, None
    
    # Return the latest model
    latest_model = max(model_files, key=lambda p: p.stat().st_mtime)
    return True, str(latest_model)


def check_telegram_token() -> bool:
    """Check if Telegram token is configured."""
    settings = get_settings()
    token = settings.telegram_token
    
    if not token:
        return False
    
    if token == "your_telegram_bot_token_here":
        return False
    
    return True


async def validate_startup() -> StartupResult:
    """
    Perform all startup validations.
    
    Returns:
        StartupResult with validation results
    """
    result = StartupResult(success=True)
    
    logger.info("=" * 60)
    logger.info("STARTUP VALIDATION")
    logger.info("=" * 60)
    
    # 1. Check Telegram token
    if not check_telegram_token():
        result.add_error("TELEGRAM_TOKEN not configured or invalid")
        result.success = False
    else:
        logger.info("[OK] Telegram token configured")
    
    # 2. Check database connectivity
    result.db_available = await check_database_connectivity()
    if not result.db_available:
        result.add_error("Cannot connect to database after 3 attempts")
        result.success = False
    else:
        logger.info("[OK] Database connection verified")
    
    # 3. Check ML model
    model_available, model_path = check_model_availability()
    result.model_loaded = model_available
    
    if not model_available:
        result.add_warning(
            "No ML model found. Bot will run in DEGRADED mode. "
            "Train a model with: python -m src.app.train"
        )
    else:
        logger.info(f"[OK] ML model found: {model_path}")
    
    logger.info("=" * 60)
    
    if result.success:
        if result.warnings:
            logger.info(f"Startup validation PASSED with {len(result.warnings)} warning(s)")
        else:
            logger.info("Startup validation PASSED")
    else:
        logger.error(f"Startup validation FAILED with {len(result.errors)} error(s)")
    
    return result


async def ensure_startup_requirements() -> bool:
    """
    Validate startup and fail fast if critical requirements not met.
    
    Returns:
        True if startup can proceed
        
    Raises:
        SystemExit if critical requirements not met
    """
    result = await validate_startup()
    
    if not result.success:
        logger.error("Cannot start application due to failed startup validation")
        for error in result.errors:
            logger.error(f"  - {error}")
        return False
    
    return True

