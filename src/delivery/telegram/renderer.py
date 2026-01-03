"""
Рендерер сигналов для разных уровней интерфейса.
"""
from __future__ import annotations

from decimal import Decimal

from src.config import RegimeTrend, RegimeVolatility, SignalDirection
from src.signals.explanation import SignalExplanation
from src.signals.generator import SignalCandidate
from src.strategy.ml_engine.decision_context import MLDecisionContext


class SignalRenderer:
    """Рендерер сигналов для разных уровней интерфейса."""

    @staticmethod
    def _fmt_price(price: Decimal) -> str:
        """Форматировать цену."""
        return f"{float(price):.8g}"

    @staticmethod
    def _get_risk_emoji(risk_level: float) -> str:
        """Получить эмодзи для уровня риска."""
        if risk_level <= 0.33:
            return "🟢"
        elif risk_level <= 0.66:
            return "🟡"
        else:
            return "🔴"

    @staticmethod
    def render_beginner(
        signal: SignalCandidate,
        context: MLDecisionContext | None = None,
        explanation: SignalExplanation | None = None,
        rejection_reasons: list[str] | None = None,
    ) -> str:
        """
        Рендер для уровня Beginner.
        
        Формат по заданию:
        🟢 Покупка ADA (1h)
        📊 Рынок в восходящем тренде
        ⚖️ Риск: средний
        🎯 Потенциальная прибыль выше риска
        
        ⚠️ Не рискуй более 1–2% депозита
        """
        direction_emoji = {
            SignalDirection.BUY: "🟢",
            SignalDirection.SELL: "🔴",
        }
        emoji = direction_emoji.get(signal.direction, "⚪")

        # Направление и символ
        direction_text = {
            SignalDirection.BUY: "Покупка",
            SignalDirection.SELL: "Продажа",
        }.get(signal.direction, signal.direction.value)
        
        lines = [
            f"{emoji} {direction_text} {signal.symbol} ({signal.timeframe})",
        ]

        # Рынок в тренде (простыми словами)
        if signal.regime:
            trend_text = {
                RegimeTrend.UP: "📊 Рынок в восходящем тренде",
                RegimeTrend.DOWN: "📊 Рынок в нисходящем тренде",
                RegimeTrend.RANGE: "📊 Рынок во флэте",
            }.get(signal.regime.trend, "📊 Рынок в тренде")
            lines.append(trend_text)

        # Риск
        if context and context.risk_level is not None:
            risk_emoji = SignalRenderer._get_risk_emoji(context.risk_level)
            risk_category = context.get_risk_level_category()
            risk_text = {
                "LOW": "низкий",
                "MEDIUM": "средний",
                "HIGH": "высокий",
            }.get(risk_category, "средний")
            lines.append(f"{risk_emoji} Риск: {risk_text}")
        else:
            lines.append("⚖️ Риск: средний")

        # Потенциальная прибыль выше риска
        if signal.risk_reward and signal.risk_reward >= 1.5:
            lines.append("🎯 Потенциальная прибыль выше риска")
        elif signal.risk_reward and signal.risk_reward >= 1.0:
            lines.append("🎯 Потенциальная прибыль равна риску")
        else:
            lines.append("🎯 Потенциальная прибыль ниже риска")

        # Пустая строка перед предупреждением
        lines.append("")

        # Предупреждение
        lines.append("⚠️ Не рискуй более 1–2% депозита")

        return "\n".join(lines)

    @staticmethod
    def render_advanced(
        signal: SignalCandidate,
        context: MLDecisionContext | None = None,
        explanation: SignalExplanation | None = None,
        rejection_reasons: list[str] | None = None,
    ) -> str:
        """
        Рендер для уровня Advanced.
        
        Показывает:
        - Confidence %
        - Decision score
        - R:R
        - Regime (UP/RANGE)
        - Reason for rejection (если отклонён)
        """
        direction_emoji = {
            SignalDirection.BUY: "🟢",
            SignalDirection.SELL: "🔴",
        }
        emoji = direction_emoji.get(signal.direction, "⚪")

        lines = [
            f"{emoji} *{signal.direction.value}* | {signal.symbol} {signal.timeframe}",
            "━━━━━━━━━━━━━━━━━━━━━",
            "",
        ]

        # Confidence (по заданию: первый элемент)
        if context:
            lines.append(f"*Confidence:* `{context.adjusted_confidence:.0%}`")
        
        # R:R (по заданию: второй элемент)
        lines.append(f"*R:R* = `{signal.risk_reward:.1f}`")
        
        # Regime (по заданию: третий элемент)
        regime_trend_emoji = {
            RegimeTrend.UP: "📈",
            RegimeTrend.DOWN: "📉",
            RegimeTrend.RANGE: "📊",
        }
        trend_emoji = regime_trend_emoji.get(signal.regime.trend, "")
        vol_text = {
            RegimeVolatility.HIGH: "High Vol",
            RegimeVolatility.LOW: "Low Vol",
            RegimeVolatility.NORMAL: "Normal Vol",
        }
        vol_str = vol_text.get(signal.regime.volatility, "")
        lines.append(f"*Regime:* `{signal.regime.trend.value}` / `{vol_str}`")
        
        # Decision score (по заданию: последний элемент в примере)
        if context and context.decision_score is not None:
            score_emoji = "✅" if context.decision_score > 0 else "⚠️"
            lines.append(f"*Decision score:* {score_emoji} `{context.decision_score:+.2f}`")
        
        lines.append("")

        # Причины отклонения (если есть)
        reasons = rejection_reasons or signal.rejection_reasons
        if reasons:
            lines.append("*Причины отклонения:*")
            for reason in reasons:
                lines.append(f"  • {reason}")
            lines.append("")

        # Entry/SL/TP
        lines.append("*Entry Zone:*")
        lines.append(f"• Цена: `{SignalRenderer._fmt_price(signal.entry_price)}`")
        lines.append(
            f"• Зона: `{SignalRenderer._fmt_price(signal.entry_zone_low)}` — "
            f"`{SignalRenderer._fmt_price(signal.entry_zone_high)}`"
        )
        lines.append("")
        lines.append(f"🛑 *Stop Loss:* `{SignalRenderer._fmt_price(signal.stop_loss)}`")
        lines.append("")
        lines.append("🎯 *Take Profits:*")
        lines.append(f"• TP1: `{SignalRenderer._fmt_price(signal.tp1)}`")
        lines.append(f"• TP2: `{SignalRenderer._fmt_price(signal.tp2)}`")
        lines.append(f"• TP3: `{SignalRenderer._fmt_price(signal.tp3)}`")
        lines.append("")

        # Объяснение
        if explanation:
            all_reasons = explanation.to_list()
            if all_reasons:
                lines.append("*Причины:*")
                for reason in all_reasons:
                    lines.append(f"• {reason}")
                lines.append("")

        return "\n".join(lines)

    @staticmethod
    def render_pro(
        signal: SignalCandidate,
        context: MLDecisionContext | None = None,
        explanation: SignalExplanation | None = None,
        rejection_reasons: list[str] | None = None,
    ) -> str:
        """
        Рендер для уровня Pro.
        
        Показывает:
        - raw_confidence / adjusted_confidence
        - threshold
        - decision_score
        - feature highlights
        - rejection pipeline
        """
        direction_emoji = {
            SignalDirection.BUY: "🟢",
            SignalDirection.SELL: "🔴",
        }
        emoji = direction_emoji.get(signal.direction, "⚪")

        lines = [
            f"{emoji} *{signal.direction.value}* | {signal.symbol} {signal.timeframe}",
            "━━━━━━━━━━━━━━━━━━━━━",
            "",
        ]

        # ML Decision блок (по заданию: ML: BUY (0.82 → 0.78))
        if context:
            lines.append(f"*ML:* `{signal.direction.value}` (`{context.raw_confidence:.0%}` → `{context.adjusted_confidence:.0%}`)")
            lines.append(f"*Threshold:* `{context.threshold_used:.0%}`")
            if context.decision_score is not None:
                score_emoji = "✅" if context.decision_score > 0 else "❌"
                lines.append(f"*Score:* {score_emoji} `{context.decision_score:+.2f}`")
            lines.append("")

        # Risk блок
        lines.append("⚠️ *Risk Assessment:*")
        lines.append(f"  • R:R: `1:{signal.risk_reward:.1f}`")
        if context:
            risk_emoji = SignalRenderer._get_risk_emoji(context.risk_level)
            risk_category = context.get_risk_level_category()
            lines.append(f"  • Risk: {risk_emoji} `{context.risk_level:.0%}` ({risk_category})")
        lines.append("")

        # Entry/TP/SL
        lines.append("*Entry Zone:*")
        lines.append(f"  • Цена: `{SignalRenderer._fmt_price(signal.entry_price)}`")
        lines.append(
            f"  • Зона: `{SignalRenderer._fmt_price(signal.entry_zone_low)}` — "
            f"`{SignalRenderer._fmt_price(signal.entry_zone_high)}`"
        )
        lines.append("")
        lines.append(f"🛑 *Stop Loss:* `{SignalRenderer._fmt_price(signal.stop_loss)}`")
        lines.append("")
        lines.append("🎯 *Take Profits:*")
        lines.append(f"  • TP1 (33%): `{SignalRenderer._fmt_price(signal.tp1)}`")
        lines.append(f"  • TP2 (66%): `{SignalRenderer._fmt_price(signal.tp2)}`")
        lines.append(f"  • TP3 (100%): `{SignalRenderer._fmt_price(signal.tp3)}`")
        lines.append("")

        # Regime
        regime_trend_emoji = {
            RegimeTrend.UP: "📈",
            RegimeTrend.DOWN: "📉",
            RegimeTrend.RANGE: "📊",
        }
        trend_emoji = regime_trend_emoji.get(signal.regime.trend, "")
        vol_text = {
            RegimeVolatility.HIGH: "🔥 High Vol",
            RegimeVolatility.LOW: "❄️ Low Vol",
            RegimeVolatility.NORMAL: "⚖️ Normal Vol",
        }
        vol_str = vol_text.get(signal.regime.volatility, "")
        lines.append(f"{trend_emoji} *Market Regime:*")
        lines.append(f"  • Trend: `{signal.regime.trend.value}`")
        lines.append(f"  • Volatility: {vol_str}")
        lines.append("")

        # Feature highlights
        if signal.features_snapshot:
            lines.append("*Feature Highlights:*")
            features = signal.features_snapshot
            if features.ema_50_200_ratio > 1:
                lines.append(f"  • EMA ratio: `{features.ema_50_200_ratio:.2f}` (bullish)")
            elif features.ema_50_200_ratio < 1:
                lines.append(f"  • EMA ratio: `{features.ema_50_200_ratio:.2f}` (bearish)")
            if features.rsi_norm is not None:
                lines.append(f"  • RSI: `{features.rsi_norm:.2f}`")
            if features.vol_ratio is not None:
                lines.append(f"  • Volume ratio: `{features.vol_ratio:.2f}`")
            lines.append("")

        # Объяснение
        if explanation:
            all_reasons = explanation.to_list()
            if all_reasons:
                lines.append("*Explanation:*")
                for reason in all_reasons:
                    lines.append(f"  • {reason}")
                lines.append("")

        # Decision bucket
        bucket = signal.get_decision_bucket()
        bucket_emoji = {
            "STRONG": "💪",
            "NORMAL": "⚖️",
            "WEAK": "⚠️",
        }
        lines.append(f"{bucket_emoji.get(bucket.value, '')} *Decision bucket:* `{bucket.value}`")
        lines.append("")

        # Rejection Pipeline (по заданию: Rejected? ❌)
        lines.append("*Rejection Pipeline:*")
        reasons = rejection_reasons or signal.rejection_reasons
        if reasons:
            lines.append(f"  *Rejected?* ❌")
            for reason in reasons:
                lines.append(f"    • {reason}")
        else:
            lines.append(f"  *Rejected?* ✅")
        lines.append("")

        # Метаданные
        lines.append(f"🤖 Model: `{signal.model_version}`")
        lines.append(f"🕐 `{signal.timestamp.strftime('%Y-%m-%d %H:%M UTC')}`")

        return "\n".join(lines)

