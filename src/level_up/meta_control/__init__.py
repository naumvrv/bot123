"""
Meta Control — здоровье системы.

Отвечает на вопрос: МОЖНО ЛИ СЕЙЧАС ДОВЕРЯТЬ ЭТОЙ МОДЕЛИ?

Смотрит:
- последние N сделок
- expectancy
- drawdown
- серию ошибок

Может временно отключить модель (cooldown) или полностью заблокировать (kill-switch).
"""
from src.level_up.meta_control.contracts import (
    MetaStatus,
    ModelHealthStatus,
)
from src.level_up.meta_control.controller import (
    MetaController,
    MetaControllerConfig,
)

__all__ = [
    "MetaController",
    "MetaControllerConfig",
    "MetaStatus",
    "ModelHealthStatus",
]

