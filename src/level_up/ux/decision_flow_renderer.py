"""
DecisionFlowRenderer — рендеринг результатов decision-flow для Telegram.

Поддерживает три уровня интерфейса:
- Beginner: простой текст, эмодзи, понятные объяснения
- Advanced: добавляет confidence, R:R, причины
- Pro: полный дамп всех уровней decision-flow

Этот рендерер дополняет существующий SignalRenderer,
добавляя возможность рендерить DecisionFlowResult.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from src.config import RegimeTrend, RegimeVolatility, SignalDirection

if TYPE_CHECKING:
    from src.level_up.decision_flow.contracts import DecisionFlowResult, DecisionStatus


class DecisionFlowRenderer:
    """Рендерер результатов DecisionFlow для Telegram."""
    
    @staticmethod
    def render_beginner(result: "DecisionFlowResult") -> str:
        """
        Рендер для Beginner.
        
        Формат:
        🟢 Покупка BTC (1h)
        📊 Рынок в восходящем тренде
        ⚖️ Риск: средний
        🎯 Потенциальная прибыль выше риска
        
        ⚠️ Не рискуй более 1–2% депозита
        
        или при блокировке:
        
        ❌ Торговля не рекомендована
        📊 Причина: неблагоприятный режим рынка
        """
        from src.level_up.decision_flow.contracts import DecisionStatus
        
        lines = []
        
        # BLOCK
        if result.status == DecisionStatus.BLOCK:
            lines.append("❌ Торговля не рекомендована")
            if result.reasons:
                for reason in result.reasons[:2]:  # Максимум 2 причины для новичков
                    lines.append(f"📊 {reason}")
            lines.append("")
            lines.append("💡 Дождитесь благоприятного момента")
            return "\n".join(lines)
        
        # HOLD
        if result.status == DecisionStatus.HOLD:
            lines.append("⏸️ Сигналов пока нет")
            lines.append("")
            lines.append("📊 Модель не видит подходящего сценария")
            lines.append("💡 Это нормально — бот чаще говорит «не торгуй»")
            return "\n".join(lines)
        
        # ERROR
        if result.status == DecisionStatus.ERROR:
            lines.append("⚠️ Не удалось проанализировать")
            lines.append("")
            lines.append("💡 Попробуйте позже")
            return "\n".join(lines)
        
        # ALLOW или LIMIT — есть сигнал
        if not result.has_signal or result.signal_result is None:
            lines.append("⏸️ Сигналов пока нет")
            return "\n".join(lines)
        
        signal = result.signal_result.candidate
        assert signal is not None
        
        direction_emoji = {
            SignalDirection.BUY: "🟢",
            SignalDirection.SELL: "🔴",
        }
        emoji = direction_emoji.get(signal.direction, "⚪")
        direction_text = {
            SignalDirection.BUY: "Покупка",
            SignalDirection.SELL: "Продажа",
        }.get(signal.direction, signal.direction.value)
        
        lines.append(f"{emoji} {direction_text} {signal.symbol} ({signal.timeframe})")
        
        # Режим рынка
        if signal.regime:
            trend_text = {
                RegimeTrend.UP: "📊 Рынок в восходящем тренде",
                RegimeTrend.DOWN: "📊 Рынок в нисходящем тренде",
                RegimeTrend.RANGE: "📊 Рынок во флэте",
            }.get(signal.regime.trend, "📊 Рынок в тренде")
            lines.append(trend_text)
        
        # Риск (упрощённо)
        if signal.risk_reward and signal.risk_reward >= 2.0:
            lines.append("⚖️ Риск: низкий")
            lines.append("🎯 Потенциальная прибыль выше риска")
        elif signal.risk_reward and signal.risk_reward >= 1.5:
            lines.append("⚖️ Риск: средний")
            lines.append("🎯 Потенциальная прибыль выше риска")
        else:
            lines.append("⚖️ Риск: повышенный")
        
        # LIMIT — ограничения
        if result.status == DecisionStatus.LIMIT:
            lines.append("")
            lines.append("⚠️ *Есть ограничения:*")
            for reason in result.reasons:
                lines.append(f"• {reason}")
        
        lines.append("")
        lines.append("⚠️ Не рискуй более 1–2% депозита")
        
        return "\n".join(lines)
    
    @staticmethod
    def render_advanced(result: "DecisionFlowResult") -> str:
        """
        Рендер для Advanced.
        
        Показывает:
        - Статус (ALLOW/BLOCK/LIMIT/HOLD)
        - Confidence и R:R
        - Причины блокировки/ограничений
        - Entry/SL/TP
        """
        from src.level_up.decision_flow.contracts import DecisionStatus
        
        lines = []
        
        # Статус
        status_emoji = {
            DecisionStatus.ALLOW: "✅",
            DecisionStatus.LIMIT: "🟡",
            DecisionStatus.BLOCK: "❌",
            DecisionStatus.HOLD: "⏸️",
            DecisionStatus.ERROR: "⚠️",
        }
        emoji = status_emoji.get(result.status, "❓")
        lines.append(f"{emoji} *Status:* `{result.status.value.upper()}`")
        lines.append(f"📍 *{result.symbol}* ({result.timeframe})")
        lines.append("━━━━━━━━━━━━━━━━━━━━━")
        lines.append("")
        
        # BLOCK / HOLD / ERROR
        if result.status in (DecisionStatus.BLOCK, DecisionStatus.HOLD, DecisionStatus.ERROR):
            if result.blocked_at_level:
                lines.append(f"*Stopped at:* `{result.blocked_at_level}`")
            if result.reasons:
                lines.append("")
                lines.append("*Reasons:*")
                for reason in result.reasons:
                    lines.append(f"  • {reason}")
            return "\n".join(lines)
        
        # ALLOW / LIMIT
        if not result.has_signal or result.signal_result is None:
            lines.append("No signal generated")
            return "\n".join(lines)
        
        signal = result.signal_result.candidate
        assert signal is not None
        
        direction_emoji = {
            SignalDirection.BUY: "🟢",
            SignalDirection.SELL: "🔴",
        }
        dir_emoji = direction_emoji.get(signal.direction, "⚪")
        lines.append(f"{dir_emoji} *{signal.direction.value}*")
        lines.append("")
        
        # Confidence & R:R
        lines.append(f"*Confidence:* `{signal.confidence:.0%}`")
        lines.append(f"*R:R:* `{signal.risk_reward:.1f}`")
        lines.append("")
        
        # Regime
        if signal.regime:
            lines.append(f"*Regime:* `{signal.regime.trend.value}` / `{signal.regime.volatility.value}`")
            lines.append("")
        
        # Risk Decision (если есть)
        if result.risk_decision:
            rd = result.risk_decision
            lines.append(f"*Risk Engine:* `{rd.status.value}`")
            if rd.limits:
                lines.append(f"*Limits:* {', '.join([l.value for l in rd.limits])}")
            lines.append("")
        
        # Entry/SL/TP
        lines.append("*Entry:*")
        lines.append(f"  • Price: `{float(signal.entry_price):.8g}`")
        lines.append(f"  • Zone: `{float(signal.entry_zone_low):.8g}` — `{float(signal.entry_zone_high):.8g}`")
        lines.append("")
        lines.append(f"🛑 *SL:* `{float(signal.stop_loss):.8g}`")
        lines.append("")
        lines.append("🎯 *TP:*")
        lines.append(f"  • TP1: `{float(signal.tp1):.8g}`")
        lines.append(f"  • TP2: `{float(signal.tp2):.8g}`")
        lines.append(f"  • TP3: `{float(signal.tp3):.8g}`")
        
        # Ограничения
        if result.status == DecisionStatus.LIMIT and result.reasons:
            lines.append("")
            lines.append("*Limitations:*")
            for reason in result.reasons:
                lines.append(f"  • {reason}")
        
        return "\n".join(lines)
    
    @staticmethod
    def render_pro(result: "DecisionFlowResult") -> str:
        """
        Рендер для Pro.
        
        Показывает:
        - Полный статус всех уровней decision-flow
        - Regime | WhaleRisk | RiskEngine | Meta
        - Детали каждого уровня
        """
        from src.level_up.decision_flow.contracts import DecisionStatus
        
        lines = []
        
        # Header
        status_emoji = {
            DecisionStatus.ALLOW: "✅",
            DecisionStatus.LIMIT: "🟡",
            DecisionStatus.BLOCK: "❌",
            DecisionStatus.HOLD: "⏸️",
            DecisionStatus.ERROR: "⚠️",
        }
        emoji = status_emoji.get(result.status, "❓")
        lines.append(f"{emoji} *{result.status.value.upper()}* | {result.symbol} ({result.timeframe})")
        lines.append("━━━━━━━━━━━━━━━━━━━━━")
        lines.append("")
        
        # Decision Flow Summary (одна строка по ТЗ)
        regime_ok = "✓" if result.regime_decision and result.regime_decision.allowed else "✗"
        whale_ok = "—"  # BLOCKED
        risk_ok = "✓" if result.risk_decision and result.risk_decision.is_allowed else "✗"
        meta_ok = "✓" if not result.meta_status or not result.meta_status.should_skip else "✗"
        
        lines.append(f"`Regime: {regime_ok} | Whale: {whale_ok} | Risk: {risk_ok} | Meta: {meta_ok}`")
        lines.append("")
        
        if result.blocked_at_level:
            lines.append(f"⛔ *Blocked at:* `{result.blocked_at_level}`")
            lines.append("")
        
        # [1] Market Regime Details
        lines.append("*[1] Market Regime:*")
        if result.regime_decision:
            rd = result.regime_decision
            lines.append(f"  • allowed: `{rd.allowed}`")
            if rd.trend:
                lines.append(f"  • trend: `{rd.trend.value}`")
            if rd.volatility:
                lines.append(f"  • volatility: `{rd.volatility.value}`")
            if rd.block_reasons:
                lines.append(f"  • block_reasons: {[r.value for r in rd.block_reasons]}")
        else:
            lines.append("  • (no data)")
        lines.append("")
        
        # [2] Whale Context Details
        lines.append("*[2] Whale Context:*")
        if result.whale_decision:
            wd = result.whale_decision
            lines.append(f"  • bias: `{wd.bias.value}`")
            lines.append(f"  • risk: `{wd.risk.value}`")
        else:
            lines.append("  • *(BLOCKED — awaiting data sources)*")
        lines.append("")
        
        # [3] Signal Model Details
        lines.append("*[3] Signal Model:*")
        if result.signal_result:
            sr = result.signal_result
            lines.append(f"  • model_id: `{sr.model_id}`")
            lines.append(f"  • has_signal: `{sr.has_signal}`")
            if sr.hold_reason:
                lines.append(f"  • hold_reason: `{sr.hold_reason}`")
            if sr.error:
                lines.append(f"  • error: `{sr.error}`")
            lines.append(f"  • inference_ms: `{sr.inference_time_ms:.1f}`")
        else:
            lines.append("  • (not executed)")
        lines.append("")
        
        # [4] Risk Engine Details
        lines.append("*[4] Risk Engine:*")
        if result.risk_decision:
            rd = result.risk_decision
            lines.append(f"  • status: `{rd.status.value}`")
            lines.append(f"  • confidence_ok: `{rd.confidence_ok}`")
            lines.append(f"  • rr_ok: `{rd.rr_ok}`")
            lines.append(f"  • regime_ok: `{rd.regime_ok}`")
            lines.append(f"  • volatility_ok: `{rd.volatility_ok}`")
            lines.append(f"  • whale_risk_ok: `{rd.whale_risk_ok}`")
            if rd.limits:
                lines.append(f"  • limits: {[l.value for l in rd.limits]}")
        else:
            lines.append("  • (not executed)")
        lines.append("")
        
        # [5] Meta Control Details
        lines.append("*[5] Meta Control:*")
        if result.meta_status:
            ms = result.meta_status
            lines.append(f"  • health: `{ms.health.value}`")
            lines.append(f"  • is_enabled: `{ms.is_enabled}`")
            if ms.cooldown_hours:
                lines.append(f"  • cooldown_hours: `{ms.cooldown_hours}`")
            if ms.reason:
                lines.append(f"  • reason: `{ms.reason}`")
        else:
            lines.append("  • (no data)")
        lines.append("")
        
        # Signal Details (если есть)
        if result.has_signal and result.signal_result and result.signal_result.candidate:
            signal = result.signal_result.candidate
            
            dir_emoji = {
                SignalDirection.BUY: "🟢",
                SignalDirection.SELL: "🔴",
            }.get(signal.direction, "⚪")
            
            lines.append(f"{dir_emoji} *Signal Details:*")
            lines.append(f"  • direction: `{signal.direction.value}`")
            lines.append(f"  • confidence: `{signal.confidence:.0%}`")
            lines.append(f"  • R:R: `{signal.risk_reward:.2f}`")
            lines.append(f"  • entry: `{float(signal.entry_price):.8g}`")
            lines.append(f"  • SL: `{float(signal.stop_loss):.8g}`")
            lines.append(f"  • TP1/2/3: `{float(signal.tp1):.6g}` / `{float(signal.tp2):.6g}` / `{float(signal.tp3):.6g}`")
            lines.append(f"  • model: `{signal.model_version}`")
            lines.append("")
        
        # Reasons
        if result.reasons:
            lines.append("*Reasons:*")
            for reason in result.reasons:
                lines.append(f"  • {reason}")
            lines.append("")
        
        # Metadata
        lines.append(f"⏱ *Total time:* `{result.total_time_ms:.1f}ms`")
        
        return "\n".join(lines)
    
    @staticmethod
    def get_renderer_for_level(level: str):
        """
        Получить функцию рендеринга для уровня.
        
        Args:
            level: beginner / advanced / pro
            
        Returns:
            Callable[[DecisionFlowResult], str]
        """
        renderers = {
            "beginner": DecisionFlowRenderer.render_beginner,
            "advanced": DecisionFlowRenderer.render_advanced,
            "pro": DecisionFlowRenderer.render_pro,
        }
        return renderers.get(level, DecisionFlowRenderer.render_beginner)

