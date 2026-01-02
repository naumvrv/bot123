"""
Админ-команды для Telegram бота.

Включает:
- Просмотр статистики калибровки
- Принудительный запуск калибровки
- Просмотр текущих порогов
"""
from __future__ import annotations

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from src.config import get_logger
from src.signals.calibration_service import get_calibration_service

logger = get_logger(__name__)


async def cmd_calibration_report(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Команда /calibration - показать отчёт по калибровке порогов.
    """
    if not update.effective_user:
        return

    user_id = update.effective_user.id
    logger.info(f"Received /calibration from user {user_id}")

    try:
        service = get_calibration_service()
        report = await service.get_calibration_report()

        if report["total_samples"] == 0:
            text = "📊 *Calibration Report*\n\n❌ Нет данных для калибровки.\n\nПодождите пока накопится статистика по сигналам."
        else:
            text = "📊 *Calibration Report*\n\n"
            text += f"✅ Контекстов: {report['total_contexts']}\n"
            text += f"✅ Всего сэмплов: {report['total_samples']}\n\n"
            text += "*Топ-10 контекстов:*\n\n"

            for ctx in report["contexts"][:10]:
                text += f"🔹 `{ctx['context']}`\n"
                text += f"   WR: {ctx['win_rate']:.1%} | "
                text += f"Thr: {ctx['current_threshold']:.2f}\n"
                text += f"   TP:{ctx['tp']} SL:{ctx['sl']} Exp:{ctx['expired']}\n\n"

        await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)

    except Exception as e:
        logger.error(f"Error in /calibration: {e}", exc_info=True)
        await update.message.reply_text(
            "❌ Ошибка при получении отчёта по калибровке"
        )


async def cmd_calibrate_now(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Команда /calibrate_now - принудительно запустить калибровку порогов.
    """
    if not update.effective_user:
        return

    user_id = update.effective_user.id
    logger.info(f"Received /calibrate_now from user {user_id}")

    # TODO: добавить проверку прав админа

    try:
        await update.message.reply_text("⏳ Запускаю калибровку...")

        service = get_calibration_service()
        stats = await service.calibrate_thresholds(
            lookback_days=7,
            min_samples_per_context=10,
        )

        text = "✅ *Калибровка завершена*\n\n"
        text += f"Обновлено контекстов: {stats['updated']}\n"
        text += f"Недостаточно данных: {stats['insufficient_data']}\n"
        text += f"Всего проанализировано: {stats['contexts_analyzed']}\n\n"

        if stats["adjustments"]:
            text += "*Изменения порогов:*\n\n"
            for adj in stats["adjustments"][:5]:
                direction = "🔻" if adj["new_threshold"] < adj["old_threshold"] else "🔺"
                text += f"{direction} `{adj['context']}`\n"
                text += f"   {adj['old_threshold']:.3f} → {adj['new_threshold']:.3f}\n"
                text += f"   WR={adj['win_rate']:.1%}, n={adj['sample_size']}\n\n"

        await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)

    except Exception as e:
        logger.error(f"Error in /calibrate_now: {e}", exc_info=True)
        await update.message.reply_text(
            "❌ Ошибка при калибровке"
        )





