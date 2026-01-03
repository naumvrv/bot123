"""
Dashboard Renderer — рендеринг dashboard для Telegram.

Три уровня:
- Beginner: короткий статус, без цифр
- Advanced: факты и причины
- Pro: все детали и метрики
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.level_up.dashboard.contracts import DashboardSnapshot, DashboardStatus


@dataclass
class DashboardRenderConfig:
    """Конфигурация рендеринга dashboard."""
    
    show_regime_details: bool = False  # Показывать trend/volatility
    show_whale_details: bool = False  # Показывать whale bias/risk
    show_meta_details: bool = False  # Показывать win_rate/drawdown
    show_transition: bool = False  # Показывать transition info
    show_restrictions: bool = False  # Показывать ограничения
    show_reasons: bool = True  # Показывать причины


def render_config_for_level(level: str) -> DashboardRenderConfig:
    """Получить конфигурацию рендеринга для уровня."""
    if level == "beginner":
        return DashboardRenderConfig(
            show_regime_details=False,
            show_whale_details=False,
            show_meta_details=False,
            show_transition=False,
            show_restrictions=True,
            show_reasons=True,
        )
    elif level == "advanced":
        return DashboardRenderConfig(
            show_regime_details=True,
            show_whale_details=True,
            show_meta_details=False,
            show_transition=True,
            show_restrictions=True,
            show_reasons=True,
        )
    else:  # pro
        return DashboardRenderConfig(
            show_regime_details=True,
            show_whale_details=True,
            show_meta_details=True,
            show_transition=True,
            show_restrictions=True,
            show_reasons=True,
        )


class DashboardRenderer:
    """Рендерер dashboard для Telegram."""
    
    def __init__(self, config: DashboardRenderConfig | None = None) -> None:
        self.config = config or DashboardRenderConfig()
    
    def render(self, dashboard: "DashboardSnapshot") -> str:
        """
        Рендерить dashboard в Telegram-текст.
        
        Args:
            dashboard: DashboardSnapshot
            
        Returns:
            Форматированная строка для Telegram (Markdown)
        """
        lines: list[str] = []
        
        # Заголовок
        lines.append(f"📊 *Dashboard: {dashboard.symbol}*")
        lines.append(f"⏱ {dashboard.timeframe} | {dashboard.exchange}")
        lines.append("")
        
        # Общий статус
        status_emoji = self._get_status_emoji(dashboard.status)
        lines.append(f"{status_emoji} *Статус:* {dashboard.status_reason}")
        lines.append("")
        
        # Режим рынка
        lines.append(self._render_regime(dashboard))
        
        # Transition (если включён)
        if self.config.show_transition and dashboard.transition.detected:
            lines.append(self._render_transition(dashboard))
        
        # Whale Context (если включён)
        if dashboard.whale_enabled and self.config.show_whale_details:
            lines.append(self._render_whale(dashboard))
        
        # Meta Control (для advanced/pro)
        if self.config.show_meta_details:
            lines.append(self._render_meta(dashboard))
        
        # Ограничения
        if self.config.show_restrictions and dashboard.has_restrictions:
            lines.append(self._render_restrictions(dashboard))
        
        # Причины блокировки
        if not dashboard.is_trading_allowed and self.config.show_reasons:
            lines.append(self._render_block_reasons(dashboard))
        
        return "\n".join(lines)
    
    def _get_status_emoji(self, status: "DashboardStatus") -> str:
        """Получить emoji для статуса."""
        from src.level_up.dashboard.contracts import DashboardStatus
        
        emojis = {
            DashboardStatus.OK: "🟢",
            DashboardStatus.CAUTION: "🟡",
            DashboardStatus.BLOCKED: "🔴",
        }
        return emojis.get(status, "⚪")
    
    def _render_regime(self, dashboard: "DashboardSnapshot") -> str:
        """Рендерить секцию Market Regime."""
        lines = ["*Режим рынка*"]
        
        if dashboard.regime_allowed:
            lines.append("✅ Торговля разрешена")
        else:
            lines.append("❌ Торговля заблокирована")
        
        if self.config.show_regime_details:
            if dashboard.regime_trend:
                trend_emoji = {"up": "📈", "down": "📉", "range": "➡️"}.get(
                    dashboard.regime_trend.lower(), "❓"
                )
                lines.append(f"{trend_emoji} Тренд: {dashboard.regime_trend}")
            
            if dashboard.regime_volatility:
                vol_emoji = {"low": "🟢", "medium": "🟡", "high": "🔴"}.get(
                    dashboard.regime_volatility.lower(), "⚪"
                )
                lines.append(f"{vol_emoji} Волатильность: {dashboard.regime_volatility}")
        
        return "\n".join(lines) + "\n"
    
    def _render_transition(self, dashboard: "DashboardSnapshot") -> str:
        """Рендерить секцию Transition."""
        lines = ["⚠️ *Смена режима обнаружена*"]
        
        for reason in dashboard.transition.reasons[:3]:  # Max 3 reasons
            lines.append(f"  • {reason}")
        
        return "\n".join(lines) + "\n"
    
    def _render_whale(self, dashboard: "DashboardSnapshot") -> str:
        """Рендерить секцию Whale Context."""
        lines = ["🐳 *Whale Context*"]
        
        risk_emoji = {"low": "🟢", "medium": "🟡", "high": "🔴"}.get(
            dashboard.whale_risk, "⚪"
        )
        lines.append(f"{risk_emoji} Риск: {dashboard.whale_risk}")
        
        if dashboard.whale_bias != "neutral":
            bias_emoji = {"bullish": "📈", "bearish": "📉"}.get(dashboard.whale_bias, "➡️")
            lines.append(f"{bias_emoji} Bias: {dashboard.whale_bias}")
        
        for reason in dashboard.whale_reasons[:2]:  # Max 2 reasons
            lines.append(f"  • {reason}")
        
        return "\n".join(lines) + "\n"
    
    def _render_meta(self, dashboard: "DashboardSnapshot") -> str:
        """Рендерить секцию Meta Control."""
        lines = ["🧠 *Модель*"]
        
        health_emoji = {
            "healthy": "🟢",
            "degraded": "🟡",
            "cooldown": "⏸️",
            "disabled": "🔴",
        }.get(dashboard.meta_health, "⚪")
        
        lines.append(f"{health_emoji} Статус: {dashboard.meta_health}")
        
        if dashboard.meta_win_rate > 0:
            lines.append(f"📊 Win Rate: {dashboard.meta_win_rate:.0%}")
        
        if dashboard.meta_drawdown > 0:
            lines.append(f"📉 Drawdown: {dashboard.meta_drawdown:.1f}%")
        
        if dashboard.meta_cooldown_hours > 0:
            lines.append(f"⏱ Cooldown: {dashboard.meta_cooldown_hours}h")
        
        if dashboard.meta_reason:
            lines.append(f"ℹ️ {dashboard.meta_reason}")
        
        return "\n".join(lines) + "\n"
    
    def _render_restrictions(self, dashboard: "DashboardSnapshot") -> str:
        """Рендерить секцию ограничений."""
        lines = ["⚠️ *Ограничения*"]
        
        for reason in dashboard.all_restriction_reasons:
            lines.append(f"  • {reason}")
        
        return "\n".join(lines) + "\n"
    
    def _render_block_reasons(self, dashboard: "DashboardSnapshot") -> str:
        """Рендерить причины блокировки."""
        lines = ["❌ *Причины блокировки*"]
        
        for reason in dashboard.all_block_reasons[:5]:  # Max 5 reasons
            lines.append(f"  • {reason}")
        
        return "\n".join(lines) + "\n"


# Shortcut functions for each level
def render_dashboard_beginner(dashboard: "DashboardSnapshot") -> str:
    """Рендерить dashboard для beginner."""
    config = render_config_for_level("beginner")
    renderer = DashboardRenderer(config)
    return renderer.render(dashboard)


def render_dashboard_advanced(dashboard: "DashboardSnapshot") -> str:
    """Рендерить dashboard для advanced."""
    config = render_config_for_level("advanced")
    renderer = DashboardRenderer(config)
    return renderer.render(dashboard)


def render_dashboard_pro(dashboard: "DashboardSnapshot") -> str:
    """Рендерить dashboard для pro."""
    config = render_config_for_level("pro")
    renderer = DashboardRenderer(config)
    return renderer.render(dashboard)

