"""
Маркетинговые обработчики команд.

FAQ, информация о подписках и т.д.
"""
from __future__ import annotations

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from src.config import get_logger
from src.common.logging import bind_request_id
from src.delivery.telegram.formatters import format_faq

logger = get_logger(__name__)


async def cmd_faq(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Обработчик команды /faq.
    
    Показывает часто задаваемые вопросы.
    """
    request_id = f"tg:{update.update_id}" if update and update.update_id else "tg:unknown"
    
    with bind_request_id(request_id):
        if not update.effective_user or not update.message:
            logger.warning("cmd_faq: Missing effective_user or message")
            return

        tg_user = update.effective_user
        logger.info(f"Processing /faq for user {tg_user.id} (@{tg_user.username})")

        text = format_faq()

        await update.message.reply_text(
            text,
            parse_mode=ParseMode.MARKDOWN,
        )
        logger.info(f"Successfully sent /faq response to user {tg_user.id}")

