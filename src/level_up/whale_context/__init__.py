"""
Whale Context — системный риск от крупных игроков.

Whale Context НИКОГДА не даёт вход.
Он либо:
- разрешает доверять рынку
- либо повышает осторожность
- либо запрещает сделки

Режимы:
- WHALE_CONTEXT_ENABLED=False — выключен
- WHALE_CONTEXT_LITE_ENABLED=True — Lite-версия на публичных данных (funding/OI)
- Полная версия (exchange flows) — требует платных источников (BLOCKED)
"""
from src.level_up.whale_context.contracts import (
    WhaleContextDecision,
    WhaleContextSnapshot,
    WhaleRisk,
    WhaleBias,
)
from src.level_up.whale_context.lite_evaluator import (
    WhaleContextLiteEvaluator,
    WhaleContextLiteConfig,
)


def is_whale_context_enabled() -> bool:
    """Проверить, включен ли WhaleContext."""
    from src.config import get_settings
    settings = get_settings()
    return settings.level_up_whale_context_lite_enabled


# For backwards compatibility
WHALE_CONTEXT_ENABLED = False  # Will be replaced by is_whale_context_enabled()

__all__ = [
    "WhaleContextDecision",
    "WhaleContextSnapshot",
    "WhaleRisk",
    "WhaleBias",
    "WhaleContextLiteEvaluator",
    "WhaleContextLiteConfig",
    "is_whale_context_enabled",
    "WHALE_CONTEXT_ENABLED",
]

