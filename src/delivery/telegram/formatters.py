"""
Форматирование сообщений для Telegram.
"""
from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from src.config import RegimeTrend, RegimeVolatility, SignalDirection

if TYPE_CHECKING:
    from src.app.services.dto import SettingsDTO
    from src.app.services.manual_scan import ScanSummary
    from src.signals.generator import SignalCandidate


def format_main_menu(settings: "SettingsDTO", interface_level: str = "beginner") -> str:
    """
    Форматировать главное меню.
    
    Args:
        settings: настройки пользователя
        interface_level: уровень интерфейса (beginner/advanced/pro)
    """
    tfs = ", ".join(settings.timeframes)
    level_names = {
        "beginner": "🟢 Новичок",
        "advanced": "⚖️ Продвинутый",
        "pro": "🔧 Профессионал",
    }
    level_name = level_names.get(interface_level, "🟢 Новичок")
    
    return (
        f"📊 *Crypto Signal Bot*\n\n"
        f"🎚 Уровень интерфейса: *{level_name}*\n\n"
        f"🏦 Биржа: `{settings.exchange.value.upper()}`\n"
        f"📈 Рынок: `{settings.market_type.value.upper()}`\n"
        f"⏱ Таймфреймы: `{tfs}`\n"
        f"🎯 Режим: `{settings.selection_mode.value}`\n"
        f"🔔 Частота: `{settings.frequency_profile.value}`\n\n"
        f"Выберите действие:"
    )


def format_settings_menu(settings: "SettingsDTO") -> str:
    """Форматировать меню настроек."""
    regime_status = "✓" if settings.regime_filter_enabled else "✗"
    auto_status = "✓" if settings.auto_subscribe else "✗"

    return (
        f"⚙️ *Настройки*\n\n"
        f"🏦 Биржа: `{settings.exchange.value.upper()}`\n"
        f"📊 Рынок: `{settings.market_type.value.upper()}`\n"
        f"🎯 Режим отбора: `{settings.selection_mode.value}`\n"
        f"⏱ Таймфреймы: `{', '.join(settings.timeframes)}`\n"
        f"🔔 Частота: `{settings.frequency_profile.value}`\n\n"
        f"*Фильтры:*\n"
        f"• Confidence: `{settings.confidence_threshold:.0%}`\n"
        f"• Min R:R: `{settings.min_rr:.1f}`\n"
        f"• Regime filter: `{regime_status}`\n\n"
        f"*Подписки:*\n"
        f"• Авто-подписка: `{auto_status}`\n"
        f"• Top N: `{settings.top_n}`"
    )


def format_user_stats(
    total_received: int,
    total_used: int,
    tp_count: int,
    sl_count: int,
    win_rate: float | None = None,
) -> str:
    """
    Форматировать персональную статистику пользователя.
    
    Args:
        total_received: всего сигналов получено
        total_used: сигналов использовано (FOLLOW)
        tp_count: количество TP
        sl_count: количество SL
        win_rate: win rate (TP / (TP + SL)) или None
    """
    lines = [
        "📊 *Ваша статистика*\n",
        f"📨 *Сигналов получено:* `{total_received}`",
        f"✅ *Сигналов использовано:* `{total_used}`",
        "",
        "*Результаты:*",
        f"🎯 Take Profit: `{tp_count}`",
        f"🛑 Stop Loss: `{sl_count}`",
    ]

    if win_rate is not None:
        win_emoji = "🟢" if win_rate >= 0.5 else "🔴"
        lines.append(f"{win_emoji} *Win Rate:* `{win_rate:.0%}`")
    elif tp_count + sl_count > 0:
        calculated_wr = tp_count / (tp_count + sl_count)
        win_emoji = "🟢" if calculated_wr >= 0.5 else "🔴"
        lines.append(f"{win_emoji} *Win Rate:* `{calculated_wr:.0%}`")

    return "\n".join(lines)


def format_welcome() -> str:
    """
    Форматировать Welcome сообщение (экран 1).
    
    По ТЗ из 04_ux_уровни_подписки_telegram_ux.md
    """
    return (
        "👋 *Добро пожаловать в NAUM*\n\n"
        "Это не торговый бот.\n"
        "Это система принятия решений.\n\n"
        "NAUM анализирует рынок, поведение крупных игроков\n"
        "и уровень риска — и показывает,\n"
        "КОГДА НЕ СТОИТ ТОРГОВАТЬ.\n\n"
        "📌 Подходит для:\n"
        "— спота\n"
        "— фьючерсов\n"
        "— ручной торговли\n\n"
        "Выберите уровень, с которого хотите начать."
    )


def format_onboarding_what_does_naum() -> str:
    """
    Форматировать экран "Что делает NAUM" (экран 3).
    """
    return (
        "📚 *Что делает NAUM*\n\n"
        "NAUM анализирует:\n\n"
        "📊 *Состояние рынка*\n"
        "— тренд или флэт\n"
        "— волатильность\n"
        "— риск\n\n"
        "🐳 *Активность крупных игроков*\n"
        "— приток средств на биржи\n"
        "— вывод средств\n"
        "— давление на цену\n\n"
        "⚠️ *Риски*\n"
        "— фьючерсы\n"
        "— перегретый рынок\n"
        "— опасные зоны"
    )


def format_onboarding_what_naum_doesnt_do() -> str:
    """
    Форматировать экран "Чего NAUM НЕ делает" (экран 4).
    """
    return (
        "📚 *Важно понимать*\n\n"
        "❌ NAUM не гарантирует прибыль\n"
        "❌ NAUM не даёт \"точки входа с плечом\"\n"
        "❌ NAUM не копирует сделки китов\n\n"
        "NAUM — фильтр и защита."
    )


def format_onboarding_main_idea() -> str:
    """
    Форматировать экран "Главная идея" (экран 5).
    """
    return (
        "💡 *Главная идея*\n\n"
        "Большинство теряет деньги не потому,\n"
        "что рынок плохой.\n\n"
        "А потому, что торгует тогда,\n"
        "когда торговать НЕ НУЖНО.\n\n"
        "NAUM создан, чтобы этого избежать."
    )


def format_help() -> str:
    """Форматировать справку."""
    return (
        "📚 *Справка*\n\n"
        "Основные команды:\n"
        "• `/start` — регистрация и главное меню\n"
        "• `/menu` — главное меню\n"
        "• `/settings` — настройки\n"
        "• `/mode` — выбор уровня интерфейса\n"
        "• `/scan` — ручное сканирование рынка\n"
        "• `/my_stats` — ваша статистика\n"
        "• `/faq` — часто задаваемые вопросы\n"
        "• `/help` — эта справка\n\n"
        "Уровни интерфейса:\n"
        "• 🟢 Новичок — простой интерфейс\n"
        "• ⚖️ Продвинутый — детальная информация\n"
        "• 🔧 Профессионал — полная информация"
    )


def format_faq() -> str:
    """
    Форматировать FAQ (часто задаваемые вопросы).
    
    По ТЗ из 08_маркетинг.md
    """
    return (
        "❓ *Часто задаваемые вопросы*\n\n"
        "*Что такое NAUM?*\n"
        "NAUM — это система принятия решений, которая помогает вам НЕ ТЕРЯТЬ деньги.\n"
        "NAUM анализирует рынок, поведение крупных игроков и уровень риска,\n"
        "и показывает, КОГДА НЕ СТОИТ ТОРГОВАТЬ.\n\n"
        "*NAUM торгует за меня?*\n"
        "Нет. NAUM не торгует автоматически. Это не торговый бот.\n"
        "NAUM — фильтр и защита для вашей ручной торговли.\n\n"
        "*NAUM гарантирует прибыль?*\n"
        "Нет. NAUM не гарантирует прибыль и не даёт \"точки входа с плечом\".\n"
        "NAUM помогает избежать торговли в опасные моменты.\n\n"
        "*Для каких рынков подходит NAUM?*\n"
        "• Спот (spot trading)\n"
        "• Фьючерсы (futures)\n"
        "• Ручная торговля\n\n"
        "*Как работает NAUM?*\n"
        "NAUM анализирует:\n"
        "• Состояние рынка (тренд, волатильность, риск)\n"
        "• Активность крупных игроков (китов)\n"
        "• Уровень риска (фьючерсы, перегретый рынок)\n\n"
        "И показывает, когда торговать НЕ РЕКОМЕНДУЕТСЯ.\n\n"
        "*Уровни подписки*\n"
        "• 🆓 FREE — только спот, базовые функции\n"
        "• ⭐ PREMIUM — спот + фьючерсы, Whale Context\n"
        "• 🔥 PRO — все рынки, полный Risk Engine, Meta Control"
    )


def format_setting_updated(setting_name: str, value: str) -> str:
    """Форматировать сообщение об обновлении настройки."""
    return f"✅ Настройка *{setting_name}* изменена на: `{value}`"


def format_signal_cancelled(symbol: str, timeframe: str, reason: str) -> str:
    """Форматировать сообщение об отмене сигнала."""
    return (
        f"❌ *Сигнал отменён*\n\n"
        f"*{symbol}* {timeframe}\n\n"
        f"*Причина:* {reason}"
    )


def format_signal_updated(symbol: str, timeframe: str, changes: str) -> str:
    """Форматировать сообщение об обновлении сигнала."""
    return (
        f"🔄 *Сигнал обновлён*\n\n"
        f"*{symbol}* {timeframe}\n\n"
        f"*Изменения:* {changes}"
    )


def format_signal_candidate_short(signal: SignalCandidate, show_confidence: bool = True) -> str:
    """
    Короткий формат сигнала для списка.
    
    Args:
        signal: кандидат на сигнал
        show_confidence: показывать ли confidence (False для режима новичка)
    """
    direction_emoji = {
        SignalDirection.BUY: "🟢",
        SignalDirection.SELL: "🔴",
    }
    emoji = direction_emoji.get(signal.direction, "⚪")
    if show_confidence:
        return f"{emoji} {signal.symbol} {signal.timeframe} | {signal.direction.value} | {signal.confidence:.0%}"
    else:
        return f"{emoji} {signal.symbol} {signal.timeframe} | {signal.direction.value}"


def format_signal_details(signal: SignalCandidate) -> str:
    """Подробный формат сигнала из SignalCandidate."""
    direction_emoji = {
        SignalDirection.BUY: "🟢",
        SignalDirection.SELL: "🔴",
    }
    emoji = direction_emoji.get(signal.direction, "⚪")

    def fmt_price(p: Decimal) -> str:
        return f"{float(p):.8g}"

    reason_text = "\n".join(f"• {r}" for r in signal.reason)

    return (
        f"{emoji} *{signal.symbol}* | {signal.timeframe} | *{signal.direction.value}*\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"📊 *Confidence:* `{signal.confidence:.0%}`\n"
        f"⚖️ *R:R:* `1:{signal.risk_reward:.1f}`\n\n"
        f"*Entry Zone:*\n"
        f"• Цена: `{fmt_price(signal.entry_price)}`\n"
        f"• Зона: `{fmt_price(signal.entry_zone_low)}` — `{fmt_price(signal.entry_zone_high)}`\n\n"
        f"🛑 *Stop Loss:* `{fmt_price(signal.stop_loss)}`\n\n"
        f"🎯 *Take Profits:*\n"
        f"• TP1: `{fmt_price(signal.tp1)}`\n"
        f"• TP2: `{fmt_price(signal.tp2)}`\n"
        f"• TP3: `{fmt_price(signal.tp3)}`\n\n"
        f"*Reason:*\n{reason_text}\n\n"
        f"🤖 Model: `{signal.model_version}`"
    )


def format_subscription_added(symbol: str) -> str:
    """Форматировать сообщение о добавлении подписки."""
    return f"✅ Символ *{symbol}* добавлен в watchlist"


def format_subscription_removed(symbol: str) -> str:
    """Форматировать сообщение об удалении подписки."""
    return f"❌ Символ *{symbol}* удалён из watchlist"


def format_symbol_muted(symbol: str) -> str:
    """Форматировать сообщение о mute символа."""
    return f"🔕 Уведомления для *{symbol}* отключены"


def format_tf_disabled(timeframe: str) -> str:
    """Форматировать сообщение об отключении таймфрейма."""
    return f"🔕 Таймфрейм `{timeframe}` убран из ваших настроек"


def format_scan_by_tf(summary: ScanSummary) -> str:
    """Форматировать результаты скана по таймфреймам."""
    lines = ["📊 *Результаты по таймфреймам:*\n"]
    
    for tf, stats in summary.stats_by_tf.items():
        lines.append(f"*{tf}:*")
        total = stats.buy + stats.sell + stats.hold
        lines.append(f"  • Сигналов: `{total}` (BUY: {stats.buy}, SELL: {stats.sell}, HOLD: {stats.hold})")
        lines.append("")
    
    return "\n".join(lines)


def format_scan_results_v2(summary: ScanSummary, show_confidence: bool = True) -> str:
    """
    Форматировать результаты сканирования (v2).
    
    Args:
        summary: результаты сканирования
        show_confidence: показывать ли confidence (False для режима новичка)
    """
    if summary.signals:
        lines = [f"✅ *Найдено сигналов: {len(summary.signals)}*\n"]
        for sig in summary.signals[:5]:
            lines.append(format_signal_candidate_short(sig, show_confidence=show_confidence))
        return "\n".join(lines)
    else:
        return "❌ *Сигналов не найдено*"


def format_scan_debug_explain(summary: ScanSummary, confidence_threshold: float) -> str:
    """Форматировать объяснение результатов скана (debug)."""
    lines = ["\n*Объяснение:*"]
    
    if summary.debug_stats:
        total = sum(summary.debug_stats.values())
        for reason, count in summary.debug_stats.items():
            pct = count / total * 100 if total > 0 else 0
            lines.append(f"• {reason}: `{count}` ({pct:.0f}%)")
    
    return "\n".join(lines)
