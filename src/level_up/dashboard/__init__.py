"""
Dashboard модуль — экран состояния рынка.

Показывает:
- Режим рынка (trend/volatility/allowed)
- Transition (смена режима)
- Whale Context Lite (риск от китов)
- Meta Control (здоровье модели)

Для разных уровней пользователей:
- Beginner: короткий статус без цифр
- Advanced: факты и причины
- Pro: все детали и метрики
"""
from src.level_up.dashboard.contracts import (
    DashboardSnapshot,
    DashboardStatus,
    TransitionInfo,
)
from src.level_up.dashboard.builder import DashboardBuilder
from src.level_up.dashboard.renderer import (
    DashboardRenderer,
    DashboardRenderConfig,
    render_config_for_level,
    render_dashboard_beginner,
    render_dashboard_advanced,
    render_dashboard_pro,
)

__all__ = [
    "DashboardSnapshot",
    "DashboardStatus",
    "TransitionInfo",
    "DashboardBuilder",
    "DashboardRenderer",
    "DashboardRenderConfig",
    "render_config_for_level",
    "render_dashboard_beginner",
    "render_dashboard_advanced",
    "render_dashboard_pro",
]

