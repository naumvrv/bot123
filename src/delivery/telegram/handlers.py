"""
Обработчики команд и callback'ов Telegram.
"""
from __future__ import annotations

import asyncio
from datetime import UTC

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from src.config import Exchange, FrequencyProfile, MarketType, SelectionMode, get_logger
from src.delivery.telegram.formatters import (
    format_help,
    format_main_menu,
    format_scan_by_tf,
    format_scan_debug_explain,
    format_scan_results_v2,
    format_setting_updated,
    format_settings_menu,
    format_signal_candidate_short,
    format_signal_details,
    format_subscription_added,
    format_subscription_removed,
    format_symbol_muted,
    format_tf_disabled,
    format_user_stats,
)
from src.delivery.telegram.keyboards import (
    CallbackData,
    get_back_to_menu_keyboard,
    get_confidence_keyboard,
    get_exchange_keyboard,
    get_filters_keyboard,
    get_frequency_keyboard,
    get_main_menu_keyboard,
    get_market_keyboard,
    get_min_rr_keyboard,
    get_mode_keyboard,
    get_mode_selection_keyboard,
    get_scan_by_tf_keyboard,
    get_scan_no_signals_keyboard,
    get_scan_results_keyboard,
    get_settings_keyboard,
    get_signal_details_keyboard,
    get_subscriptions_keyboard,
    get_timeframes_keyboard,
    get_top_n_keyboard,
    get_watchlist_keyboard,
)
from src.storage import UserRepository, UserProfileRepository, get_async_session

logger = get_logger(__name__)


# ==================== Состояния для ConversationHandler ====================
class States:
    WAITING_SYMBOL = "waiting_symbol"


# ==================== Команды ====================


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик /start."""
    try:
        logger.info(f"Received /start command from user: {update.effective_user.id if update.effective_user else 'unknown'}")

        if not update.effective_user or not update.message:
            logger.warning("cmd_start: Missing effective_user or message")
            return

        tg_user = update.effective_user
        logger.info(f"Processing /start for user {tg_user.id} (@{tg_user.username})")

        async with get_async_session() as session:
            repo = UserRepository(session)
            user, created = await repo.get_or_create(
                tg_user_id=tg_user.id,
                username=tg_user.username,
                first_name=tg_user.first_name,
                last_name=tg_user.last_name,
            )

            if created:
                logger.info(f"New user registered: {tg_user.id} (@{tg_user.username})")

            settings = user.settings
            # Получаем уровень интерфейса пользователя
            profile_repo = UserProfileRepository(session)
            profile, _ = await profile_repo.get_or_create_profile(user.id)
            await session.commit()
            text = format_main_menu(settings, interface_level=profile.interface_level)

        logger.info(f"Sending response to user {tg_user.id}")
        await update.message.reply_text(
            text,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=get_main_menu_keyboard(),
        )
        logger.info(f"Successfully sent /start response to user {tg_user.id}")
    except Exception as e:
        logger.exception(f"Error in cmd_start: {e}")
        if update.message:
            try:
                await update.message.reply_text(f"❌ Ошибка при обработке команды: {str(e)[:100]}")
            except Exception:
                pass


async def cmd_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик /menu."""
    if not update.effective_user or not update.message:
        return

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            await update.message.reply_text("Сначала выполните /start")
            return

        # Получаем уровень интерфейса пользователя
        profile_repo = UserProfileRepository(session)
        profile, _ = await profile_repo.get_or_create_profile(user.id)
        await session.commit()
        text = format_main_menu(user.settings, interface_level=profile.interface_level)

    await update.message.reply_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_main_menu_keyboard(),
    )


async def cmd_settings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик /settings."""
    if not update.effective_user or not update.message:
        return

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            await update.message.reply_text("Сначала выполните /start")
            return

        text = format_settings_menu(user.settings)

    await update.message.reply_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_settings_keyboard(),
    )


async def cmd_my_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик /my_stats — персональная статистика пользователя."""
    if not update.effective_user or not update.message:
        return

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            await update.message.reply_text("Сначала выполните /start")
            return

        action_repo = UserSignalActionRepository(session)
        signal_repo = SignalRepository(session)

        # Получаем все действия пользователя
        all_actions = await action_repo.get_user_actions(user.id)
        total_received = len(all_actions)

        # Получаем FOLLOW действия
        follow_actions = await action_repo.get_user_actions(user.id, action="FOLLOW")
        total_used = len(follow_actions)

        # Подсчитываем TP/SL для FOLLOW сигналов
        tp_count = 0
        sl_count = 0

        # Получаем сигналы для FOLLOW действий
        from sqlalchemy import select
        from src.storage.models import Signal

        for action in follow_actions:
            stmt = select(Signal).where(Signal.id == action.signal_id)
            result = await session.execute(stmt)
            signal = result.scalar_one_or_none()
            if signal and signal.outcome:
                if signal.outcome == "tp":
                    tp_count += 1
                elif signal.outcome == "sl":
                    sl_count += 1

        # Форматируем статистику
        text = format_user_stats(
            total_received=total_received,
            total_used=total_used,
            tp_count=tp_count,
            sl_count=sl_count,
        )

    await update.message.reply_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_back_to_menu_keyboard(),
    )


async def cmd_mode(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик /mode — выбор уровня интерфейса."""
    if not update.effective_user or not update.message:
        return

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            await update.message.reply_text("Сначала выполните /start")
            return

        profile_repo = UserProfileRepository(session)
        profile, _ = await profile_repo.get_or_create_profile(user.id)
        await session.commit()

        current_level = profile.interface_level
        level_names = {
            "beginner": "🟢 Новичок",
            "advanced": "⚖️ Продвинутый",
            "pro": "🔧 Профессионал",
        }
        current_name = level_names.get(current_level, current_level)

        text = (
            f"🎚️ *Выбор уровня интерфейса*\n\n"
            f"Текущий уровень: *{current_name}*\n\n"
            f"Выберите уровень интерфейса:\n\n"
            f"🟢 *Новичок* — простой интерфейс с базовой информацией\n"
            f"⚖️ *Продвинутый* — детальная информация и метрики\n"
            f"🔧 *Профессионал* — полная информация для опытных трейдеров"
        )

    await update.message.reply_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_mode_selection_keyboard(),
    )


async def cmd_scan(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик /scan — запускает реальный скан."""
    if not update.effective_user or not update.message:
        return

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            await update.message.reply_text("Сначала выполните /start")
            return

        settings = user.settings

    # Показываем начальный прогресс
    msg = await update.message.reply_text(
        "🔍 *Сканирование...*\n\n⏳ Получение инструментов...",
        parse_mode=ParseMode.MARKDOWN,
    )

    # Callback для обновления прогресса
    last_update = [0]
    update_lock = asyncio.Lock()
    scan_completed = [False]  # Флаг завершения сканирования

    async def progress_callback_async(current: int, total: int) -> None:
        # Не обновляем если сканирование уже завершено
        if scan_completed[0]:
            return
        
        if current - last_update[0] >= 5 or current == total:
            async with update_lock:
                # Повторная проверка после получения lock
                if scan_completed[0]:
                    return
                if current - last_update[0] >= 5 or current == total:
                    last_update[0] = current
                    pct = int(current / total * 100) if total > 0 else 0
                    try:
                        await msg.edit_text(
                            f"🔍 *Сканирование...*\n\n⏳ {current}/{total} ({pct}%)",
                            parse_mode=ParseMode.MARKDOWN,
                        )
                    except Exception as e:
                        logger.debug(f"Failed to update progress: {e}")

    def progress_callback(current: int, total: int) -> None:
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                loop.create_task(progress_callback_async(current, total))
        except Exception as e:
            logger.debug(f"Progress callback error: {e}")

    from src.app.services.manual_scan import ManualScanService

    try:
        service = ManualScanService()

        summary = await asyncio.wait_for(
            service.scan_market(
                exchange=settings.exchange,
                market_type=settings.market_type,
                mode=settings.selection_mode,
                timeframes=settings.timeframes,
                top_n=settings.top_n,
                confidence_threshold=settings.confidence_threshold,
                min_rr=settings.min_rr,
                regime_filter_enabled=settings.regime_filter_enabled,
                progress_callback=progress_callback,
            ),
            timeout=300.0,
        )

        # Останавливаем обновления прогресса
        scan_completed[0] = True
        
        # Даём время завершиться pending progress tasks
        await asyncio.sleep(0.2)

        context.user_data["last_scan_summary"] = summary
        context.user_data["last_scan_signals"] = summary.signals

        # Получаем уровень интерфейса пользователя для определения формата
        from src.delivery.telegram.user_context import UserContextAdapter
        user_level = await UserContextAdapter.get_user_level(user.id)
        show_confidence = user_level != "beginner"  # Новичкам не показываем confidence

        if not summary.signals:
            result_text = format_scan_results_v2(summary, show_confidence=show_confidence)
            result_text += "\n" + format_scan_debug_explain(summary, settings.confidence_threshold)

            await msg.edit_text(
                result_text,
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=get_scan_no_signals_keyboard(),
            )
        else:
            result_text = format_scan_results_v2(summary, show_confidence=show_confidence)

            await msg.edit_text(
                result_text,
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=get_scan_results_keyboard(),
            )

    except TimeoutError:
        logger.error("Scan timeout: превышен лимит времени (5 минут)")
        try:
            await msg.edit_text(
                "⏱ *Таймаут сканирования*\n\n"
                "Сканирование заняло слишком много времени (>5 минут).\n"
                "Попробуйте уменьшить количество инструментов или таймфреймов в настройках.",
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=get_back_to_menu_keyboard(),
            )
        except Exception:
            pass
    except Exception as e:
        logger.exception(f"Scan error: {e}")
        try:
            await msg.edit_text(
                f"❌ *Ошибка сканирования*\n\n`{str(e)[:200]}`",
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=get_back_to_menu_keyboard(),
            )
        except Exception:
            pass


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик /help."""
    if not update.message:
        return

    await update.message.reply_text(
        format_help(),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_back_to_menu_keyboard(),
    )


# ==================== Callback handlers ====================


async def callback_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать главное меню."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            return

        # Получаем уровень интерфейса пользователя
        profile_repo = UserProfileRepository(session)
        profile, _ = await profile_repo.get_or_create_profile(user.id)
        await session.commit()
        text = format_main_menu(user.settings, interface_level=profile.interface_level)

    await query.edit_message_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_main_menu_keyboard(),
    )


async def callback_settings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать меню настроек."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            return

        text = format_settings_menu(user.settings)

    await query.edit_message_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_settings_keyboard(),
    )


async def callback_settings_exchange(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать выбор биржи."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            return

        current = user.settings.exchange

    await query.edit_message_text(
        "🏦 *Выберите биржу:*",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_exchange_keyboard(current),
    )


async def callback_exchange_select(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Выбрать биржу."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    await query.answer()

    exchange_str = query.data.replace(CallbackData.EXCHANGE_PREFIX, "")
    exchange = Exchange(exchange_str)

    async with get_async_session() as session:
        repo = UserRepository(session)
        await repo.update_settings(update.effective_user.id, exchange=exchange)

    await query.edit_message_text(
        format_setting_updated("Биржа", exchange.value.upper()),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_exchange_keyboard(exchange),
    )


async def callback_settings_market(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать выбор рынка."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            return

        current = user.settings.market_type

    await query.edit_message_text(
        "📊 *Выберите тип рынка:*",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_market_keyboard(current),
    )


async def callback_market_select(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Выбрать рынок."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    await query.answer()

    market_str = query.data.replace(CallbackData.MARKET_PREFIX, "")
    market = MarketType(market_str)

    async with get_async_session() as session:
        repo = UserRepository(session)
        await repo.update_settings(update.effective_user.id, market_type=market)

    await query.edit_message_text(
        format_setting_updated("Рынок", market.value.upper()),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_market_keyboard(market),
    )


async def callback_settings_mode(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать выбор режима отбора."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            return

        current = user.settings.selection_mode

    await query.edit_message_text(
        "🎯 *Выберите режим отбора инструментов:*\n\n"
        "• *Liquidity* — по объёму и ликвидности\n"
        "• *Volatility* — по волатильности\n"
        "• *Auto* — автоматически по TF",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_mode_keyboard(current),
    )


async def callback_mode_level_select(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик выбора уровня интерфейса."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    await query.answer()

    # Определяем выбранный уровень
    level_map = {
        CallbackData.MODE_LEVEL_BEGINNER: "beginner",
        CallbackData.MODE_LEVEL_ADVANCED: "advanced",
        CallbackData.MODE_LEVEL_PRO: "pro",
    }
    selected_level = level_map.get(query.data)
    if not selected_level:
        await query.edit_message_text("❌ Неверный выбор уровня")
        return

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            await query.edit_message_text("❌ Пользователь не найден")
            return

        profile_repo = UserProfileRepository(session)
        profile = await profile_repo.update_profile(user.id, interface_level=selected_level)
        await session.commit()

        if not profile:
            await query.edit_message_text("❌ Ошибка обновления профиля")
            return

        level_names = {
            "beginner": "🟢 Новичок",
            "advanced": "⚖️ Продвинутый",
            "pro": "🔧 Профессионал",
        }
        level_name = level_names.get(selected_level, selected_level)

        text = f"✅ Уровень интерфейса изменён на: *{level_name}*"

    await query.edit_message_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_back_to_menu_keyboard(),
    )


async def callback_settings_interface_level(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать выбор уровня интерфейса из настроек."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            return

        profile_repo = UserProfileRepository(session)
        profile, _ = await profile_repo.get_or_create_profile(user.id)
        await session.commit()

        current_level = profile.interface_level
        level_names = {
            "beginner": "🟢 Новичок",
            "advanced": "⚖️ Продвинутый",
            "pro": "🔧 Профессионал",
        }
        current_name = level_names.get(current_level, current_level)

        text = (
            f"🎚️ *Выбор уровня интерфейса*\n\n"
            f"Текущий уровень: *{current_name}*\n\n"
            f"Выберите уровень интерфейса:\n\n"
            f"🟢 *Новичок* — простой интерфейс с базовой информацией\n"
            f"⚖️ *Продвинутый* — детальная информация и метрики\n"
            f"🔧 *Профессионал* — полная информация для опытных трейдеров"
        )

    await query.edit_message_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_mode_selection_keyboard(),
    )


async def callback_mode_select(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Выбрать режим отбора."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    await query.answer()

    mode_str = query.data.replace(CallbackData.MODE_PREFIX, "")
    mode = SelectionMode(mode_str)

    async with get_async_session() as session:
        repo = UserRepository(session)
        await repo.update_settings(update.effective_user.id, selection_mode=mode)

    await query.edit_message_text(
        format_setting_updated("Режим отбора", mode.value),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_mode_keyboard(mode),
    )


async def callback_settings_timeframes(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать выбор таймфреймов."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            return

        selected = user.settings.timeframes

    # Сохраняем в context для toggle
    context.user_data["selected_tfs"] = list(selected)

    await query.edit_message_text(
        "⏱ *Выберите таймфреймы:*\n(можно выбрать несколько)",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_timeframes_keyboard(selected),
    )


async def callback_tf_toggle(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Переключить таймфрейм."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    await query.answer()

    tf = query.data.replace(CallbackData.TF_PREFIX, "")
    selected = context.user_data.get("selected_tfs", [])

    if tf in selected:
        selected.remove(tf)
    else:
        selected.append(tf)

    context.user_data["selected_tfs"] = selected

    await query.edit_message_text(
        "⏱ *Выберите таймфреймы:*\n(можно выбрать несколько)",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_timeframes_keyboard(selected),
    )


async def callback_tf_save(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Сохранить выбранные таймфреймы."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    selected = context.user_data.get("selected_tfs", [])
    if not selected:
        await query.answer("Выберите хотя бы один таймфрейм", show_alert=True)
        return

    async with get_async_session() as session:
        repo = UserRepository(session)
        await repo.update_settings(update.effective_user.id, timeframes=selected)

    await query.edit_message_text(
        format_setting_updated("Таймфреймы", ", ".join(selected)),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_settings_keyboard(),
    )


async def callback_settings_frequency(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать выбор частоты."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            return

        current = user.settings.frequency_profile

    await query.edit_message_text(
        "🔔 *Выберите частоту сигналов:*\n\n"
        "• *Редко* — меньше сигналов, выше качество\n"
        "• *Умеренно* — баланс\n"
        "• *Часто* — больше сигналов",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_frequency_keyboard(current),
    )


async def callback_frequency_select(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Выбрать частоту."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    await query.answer()

    freq_str = query.data.replace(CallbackData.FREQ_PREFIX, "")
    freq = FrequencyProfile(freq_str)

    async with get_async_session() as session:
        repo = UserRepository(session)
        await repo.update_settings(update.effective_user.id, frequency_profile=freq)

    await query.edit_message_text(
        format_setting_updated("Частота", freq.value),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_frequency_keyboard(freq),
    )


async def callback_settings_filters(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать фильтры."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            return

        settings = user.settings

    await query.edit_message_text(
        "🎚 *Фильтры сигналов:*",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_filters_keyboard(
            settings.confidence_threshold,
            settings.min_rr,
            settings.regime_filter_enabled,
        ),
    )


async def callback_filter_confidence(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать выбор confidence threshold."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            return

        current = user.settings.confidence_threshold

    await query.edit_message_text(
        "📊 *Минимальный Confidence:*\n\n"
        "Сигналы с confidence ниже порога будут игнорироваться.",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_confidence_keyboard(current),
    )


async def callback_confidence_select(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Выбрать confidence threshold."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    await query.answer()

    value = float(query.data.replace(CallbackData.CONF_PREFIX, ""))

    async with get_async_session() as session:
        repo = UserRepository(session)
        await repo.update_settings(update.effective_user.id, confidence_threshold=value)
        user = await repo.get_by_tg_id(update.effective_user.id)

    await query.edit_message_text(
        format_setting_updated("Confidence threshold", f"{value:.0%}"),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_filters_keyboard(
            user.settings.confidence_threshold,
            user.settings.min_rr,
            user.settings.regime_filter_enabled,
        ),
    )


async def callback_filter_min_rr(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать выбор min R:R."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            return

        current = user.settings.min_rr

    await query.edit_message_text(
        "⚖️ *Минимальный Risk:Reward:*\n\n"
        "Сигналы с R:R ниже порога будут игнорироваться.",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_min_rr_keyboard(current),
    )


async def callback_min_rr_select(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Выбрать min R:R."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    await query.answer()

    value = float(query.data.replace(CallbackData.RR_PREFIX, ""))

    async with get_async_session() as session:
        repo = UserRepository(session)
        await repo.update_settings(update.effective_user.id, min_rr=value)
        user = await repo.get_by_tg_id(update.effective_user.id)

    await query.edit_message_text(
        format_setting_updated("Min R:R", f"{value:.1f}"),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_filters_keyboard(
            user.settings.confidence_threshold,
            user.settings.min_rr,
            user.settings.regime_filter_enabled,
        ),
    )


async def callback_regime_toggle(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Переключить regime filter."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            return

        new_value = not user.settings.regime_filter_enabled
        await repo.update_settings(update.effective_user.id, regime_filter_enabled=new_value)
        user = await repo.get_by_tg_id(update.effective_user.id)

    await query.edit_message_text(
        "🎚 *Фильтры сигналов:*",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_filters_keyboard(
            user.settings.confidence_threshold,
            user.settings.min_rr,
            user.settings.regime_filter_enabled,
        ),
    )


async def callback_subscriptions(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать меню подписок."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            return

        settings = user.settings

    await query.edit_message_text(
        "📋 *Подписки*\n\n"
        "Управляйте инструментами, на которые приходят push-уведомления.",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_subscriptions_keyboard(settings.auto_subscribe, settings.top_n),
    )


async def callback_sub_auto_toggle(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Переключить авто-подписку."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            return

        new_value = not user.settings.auto_subscribe
        await repo.update_settings(update.effective_user.id, auto_subscribe=new_value)
        user = await repo.get_by_tg_id(update.effective_user.id)

    await query.edit_message_text(
        "📋 *Подписки*\n\n"
        "Управляйте инструментами, на которые приходят push-уведомления.",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_subscriptions_keyboard(
            user.settings.auto_subscribe,
            user.settings.top_n,
        ),
    )


async def callback_sub_top_n(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать выбор Top N."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            return

        current = user.settings.top_n

    await query.edit_message_text(
        "📊 *Количество инструментов (Top N):*\n\n"
        "Сколько топовых инструментов отслеживать.",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_top_n_keyboard(current),
    )


async def callback_topn_select(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Выбрать Top N."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    await query.answer()

    value = int(query.data.replace(CallbackData.TOPN_PREFIX, ""))

    async with get_async_session() as session:
        repo = UserRepository(session)
        await repo.update_settings(update.effective_user.id, top_n=value)
        user = await repo.get_by_tg_id(update.effective_user.id)

    await query.edit_message_text(
        format_setting_updated("Top N", str(value)),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_subscriptions_keyboard(
            user.settings.auto_subscribe,
            user.settings.top_n,
        ),
    )


async def callback_sub_watchlist(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать watchlist."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    async with get_async_session() as session:
        repo = UserRepository(session)
        subs = await repo.get_subscriptions(update.effective_user.id)
        symbols = [s.symbol for s in subs if s.is_enabled]

    context.user_data["watchlist_page"] = 0

    if not symbols:
        text = "📝 *Watchlist пуст*\n\nДобавьте символы для отслеживания."
    else:
        text = f"📝 *Watchlist* ({len(symbols)} символов)\n\nНажмите на символ для удаления."

    await query.edit_message_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_watchlist_keyboard(symbols, page=0),
    )


async def callback_sub_add(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Запросить ввод символа для добавления."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    context.user_data["state"] = States.WAITING_SYMBOL

    await query.edit_message_text(
        "➕ *Добавить символ*\n\n"
        "Введите символ в формате `BTC/USDT` или `BTCUSDT`:",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_back_to_menu_keyboard(),
    )


async def handle_symbol_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработать ввод символа."""
    if not update.message or not update.effective_user:
        return

    if context.user_data.get("state") != States.WAITING_SYMBOL:
        return

    symbol = update.message.text.strip().upper()
    # Нормализуем формат
    if "/" not in symbol:
        # Пытаемся разбить BTCUSDT -> BTC/USDT
        for quote in ["USDT", "BTC", "ETH", "BUSD"]:
            if symbol.endswith(quote):
                symbol = f"{symbol[:-len(quote)]}/{quote}"
                break

    async with get_async_session() as session:
        repo = UserRepository(session)
        sub = await repo.add_subscription(update.effective_user.id, symbol)

    context.user_data["state"] = None

    if sub:
        await update.message.reply_text(
            format_subscription_added(symbol),
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=get_back_to_menu_keyboard(),
        )
    else:
        await update.message.reply_text(
            "❌ Не удалось добавить символ",
            reply_markup=get_back_to_menu_keyboard(),
        )


async def callback_remove_symbol(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Удалить символ из watchlist."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    await query.answer()

    symbol = query.data.replace(CallbackData.REMOVE_PREFIX, "")

    async with get_async_session() as session:
        repo = UserRepository(session)
        await repo.remove_subscription(update.effective_user.id, symbol)
        subs = await repo.get_subscriptions(update.effective_user.id)
        symbols = [s.symbol for s in subs if s.is_enabled]

    page = context.user_data.get("watchlist_page", 0)

    await query.edit_message_text(
        format_subscription_removed(symbol),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_watchlist_keyboard(symbols, page=page),
    )


async def callback_page(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Пагинация watchlist."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    await query.answer()

    page = int(query.data.replace(CallbackData.PAGE_PREFIX, ""))
    context.user_data["watchlist_page"] = page

    async with get_async_session() as session:
        repo = UserRepository(session)
        subs = await repo.get_subscriptions(update.effective_user.id)
        symbols = [s.symbol for s in subs if s.is_enabled]

    await query.edit_message_text(
        f"📝 *Watchlist* ({len(symbols)} символов)\n\nНажмите на символ для удаления.",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_watchlist_keyboard(symbols, page=page),
    )


async def callback_scan_now(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Запустить скан."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            return

        settings = user.settings

    # Показываем начальный прогресс (реальный total будет известен после получения инструментов)
    text = "🔍 *Сканирование...*\n\n⏳ Получение инструментов..."

    msg = await query.edit_message_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
    )

    # Callback для обновления прогресса
    last_update = [0]  # Используем list для mutability в closure
    update_lock = asyncio.Lock()
    scan_completed = [False]  # Флаг завершения сканирования

    async def progress_callback_async(current: int, total: int) -> None:
        """Асинхронный callback для прогресса."""
        # Не обновляем если сканирование уже завершено
        if scan_completed[0]:
            return
        
        # Обновляем не чаще чем каждые 5 задач (чтобы не спамить API)
        if current - last_update[0] >= 5 or current == total:
            async with update_lock:
                # Повторная проверка после получения lock
                if scan_completed[0]:
                    return
                if current - last_update[0] >= 5 or current == total:
                    last_update[0] = current
                    pct = int(current / total * 100) if total > 0 else 0
                    try:
                        await msg.edit_text(
                            f"🔍 *Сканирование...*\n\n⏳ {current}/{total} ({pct}%)",
                            parse_mode=ParseMode.MARKDOWN,
                        )
                    except Exception as e:
                        logger.debug(f"Failed to update progress: {e}")

    def progress_callback(current: int, total: int) -> None:
        """Синхронный wrapper для async callback."""
        try:
            # Создаём task для обновления UI без блокировки
            loop = asyncio.get_event_loop()
            if loop.is_running():
                loop.create_task(progress_callback_async(current, total))
        except Exception as e:
            logger.debug(f"Progress callback error: {e}")

    # Выполняем скан с таймаутом
    from src.app.services.manual_scan import ManualScanService

    try:
        service = ManualScanService()

        # Добавляем таймаут для сканирования (5 минут максимум)
        summary = await asyncio.wait_for(
            service.scan_market(
                exchange=settings.exchange,
                market_type=settings.market_type,
                mode=settings.selection_mode,
                timeframes=settings.timeframes,
                top_n=settings.top_n,
                confidence_threshold=settings.confidence_threshold,
                min_rr=settings.min_rr,
                regime_filter_enabled=settings.regime_filter_enabled,
                progress_callback=progress_callback,
            ),
            timeout=300.0,  # 5 минут
        )

        # Останавливаем обновления прогресса
        scan_completed[0] = True
        
        # Даём время завершиться pending progress tasks
        await asyncio.sleep(0.2)
        
        # Сохраняем summary в context для других кнопок
        context.user_data["last_scan_summary"] = summary
        context.user_data["last_scan_signals"] = summary.signals

        # Получаем уровень интерфейса пользователя для определения формата
        from src.delivery.telegram.user_context import UserContextAdapter
        user_level = await UserContextAdapter.get_user_level(user.id)
        show_confidence = user_level != "beginner"  # Новичкам не показываем confidence

        # Форматируем результат
        if not summary.signals:
            # Нет сигналов — показываем причины и быстрые действия
            result_text = format_scan_results_v2(summary, show_confidence=show_confidence)
            result_text += "\n" + format_scan_debug_explain(summary, settings.confidence_threshold)

            await msg.edit_text(
                result_text,
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=get_scan_no_signals_keyboard(),
            )
        else:
            # Есть сигналы
            result_text = format_scan_results_v2(summary, show_confidence=show_confidence)

            await msg.edit_text(
                result_text,
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=get_scan_results_keyboard(),
            )

    except TimeoutError:
        logger.error("Scan timeout: превышен лимит времени (5 минут)")
        try:
            await msg.edit_text(
                "⏱ *Таймаут сканирования*\n\n"
                "Сканирование заняло слишком много времени (>5 минут).\n"
                "Попробуйте уменьшить количество инструментов или таймфреймов в настройках.",
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=get_back_to_menu_keyboard(),
            )
        except Exception:
            pass
    except Exception as e:
        logger.exception(f"Scan error: {e}")
        try:
            await msg.edit_text(
                f"❌ *Ошибка сканирования*\n\n`{str(e)[:200]}`",
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=get_back_to_menu_keyboard(),
            )
        except Exception:
            pass


async def callback_last_signals(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать последние сигналы."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    from src.storage import SignalRepository

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            return

        settings = user.settings

        signal_repo = SignalRepository(session)
        signals = await signal_repo.get_signals_history(
            exchange=settings.exchange,
            market_type=settings.market_type,
            limit=10,
        )

    if not signals:
        await query.edit_message_text(
            "📊 *Последние сигналы*\n\nСигналов пока нет.",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=get_back_to_menu_keyboard(),
        )
        return


    # Получаем уровень интерфейса пользователя
    from src.delivery.telegram.user_context import UserContextAdapter
    user_level = await UserContextAdapter.get_user_level(user.id)
    show_confidence = user_level != "beginner"  # Новичкам не показываем confidence

    text = "📊 *Последние сигналы*\n\n"
    for sig in signals:
        direction_emoji = {"BUY": "🟢", "SELL": "🔴", "HOLD": "🟡"}
        emoji = direction_emoji.get(sig.direction.value, "⚪")
        if show_confidence:
            text += (
                f"{emoji} `{sig.symbol}` | {sig.timeframe} | "
                f"`{sig.confidence:.0%}` | R:R `1:{sig.risk_reward:.1f}`\n"
                f"   {sig.created_at.strftime('%d.%m %H:%M')}\n\n"
            )
        else:
            text += (
                f"{emoji} `{sig.symbol}` | {sig.timeframe} | "
                f"R:R `1:{sig.risk_reward:.1f}`\n"
                f"   {sig.created_at.strftime('%d.%m %H:%M')}\n\n"
            )

    await query.edit_message_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_back_to_menu_keyboard(),
    )


async def callback_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать статистику."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    from datetime import datetime, timedelta

    from src.storage import SignalRepository

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            return

        settings = user.settings
        signal_repo = SignalRepository(session)

        # Получаем сигналы за последние 7 дней
        week_ago = datetime.now(UTC) - timedelta(days=7)
        # Убираем timezone для PostgreSQL TIMESTAMP WITHOUT TIME ZONE
        week_ago = week_ago.replace(tzinfo=None)
        signals = await signal_repo.get_signals_history(
            exchange=settings.exchange,
            market_type=settings.market_type,
            start=week_ago,
            limit=1000,
        )

    if not signals:
        await query.edit_message_text(
            "📈 *Статистика*\n\nДанных пока нет.",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=get_back_to_menu_keyboard(),
        )
        return

    # Считаем статистику
    total = len(signals)
    buy_count = len([s for s in signals if s.direction.value == "BUY"])
    sell_count = len([s for s in signals if s.direction.value == "SELL"])
    hold_count = total - buy_count - sell_count

    avg_confidence = sum(s.confidence for s in signals) / total if total > 0 else 0
    avg_rr = sum(s.risk_reward for s in signals) / total if total > 0 else 0

    # По таймфреймам
    by_tf: dict[str, int] = {}
    for s in signals:
        by_tf[s.timeframe] = by_tf.get(s.timeframe, 0) + 1

    tf_stats = "\n".join(f"  • {tf}: `{cnt}`" for tf, cnt in sorted(by_tf.items()))

    text = (
        f"📈 *Статистика за 7 дней*\n\n"
        f"📊 *Всего сигналов:* `{total}`\n"
        f"• 🟢 BUY: `{buy_count}`\n"
        f"• 🔴 SELL: `{sell_count}`\n"
        f"• 🟡 HOLD: `{hold_count}`\n\n"
        f"📉 *Средние показатели:*\n"
        f"• Confidence: `{avg_confidence:.0%}`\n"
        f"• R:R: `1:{avg_rr:.1f}`\n\n"
        f"⏱ *По таймфреймам:*\n{tf_stats}"
    )

    await query.edit_message_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_back_to_menu_keyboard(),
    )


async def callback_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать справку."""
    query = update.callback_query
    if not query:
        return

    await query.answer()

    await query.edit_message_text(
        format_help(),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_back_to_menu_keyboard(),
    )


async def callback_scan_more(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать ещё сигналов из последнего скана."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    signals = context.user_data.get("last_scan_signals", [])

    if not signals or len(signals) <= 5:
        await query.edit_message_text(
            "📊 Больше сигналов нет.",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=get_back_to_menu_keyboard(),
        )
        return

    # Получаем уровень интерфейса пользователя
    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            return
        
        from src.delivery.telegram.user_context import UserContextAdapter
        user_level = await UserContextAdapter.get_user_level(user.id)
        show_confidence = user_level != "beginner"  # Новичкам не показываем confidence

    # Показываем следующие 10
    text = "📊 *Ещё сигналы:*\n\n"
    for sig in signals[5:15]:
        text += format_signal_candidate_short(sig, show_confidence=show_confidence) + "\n"

    await query.edit_message_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_back_to_menu_keyboard(),
    )


async def callback_scan_by_tf(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать результаты скана по таймфреймам."""
    query = update.callback_query
    if not query:
        return

    await query.answer()

    summary = context.user_data.get("last_scan_summary")

    if not summary:
        await query.edit_message_text(
            "📊 Нет данных о последнем скане. Запустите сканирование.",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=get_back_to_menu_keyboard(),
        )
        return

    text = format_scan_by_tf(summary)

    await query.edit_message_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_scan_by_tf_keyboard(),
    )


async def callback_signal_details(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать подробности сигнала."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    await query.answer()

    # Извлекаем signal_id из callback_data (sig:details:123)
    try:
        signal_id_str = query.data.replace(CallbackData.SIGNAL_DETAILS, "")
        signal_id = int(signal_id_str)
    except ValueError:
        await query.edit_message_text(
            "❌ Неверный ID сигнала.",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=get_back_to_menu_keyboard(),
        )
        return

    # Ищем сигнал в контексте (last_scan_signals)
    signals = context.user_data.get("last_scan_signals", [])

    # signal_id может быть индексом в списке
    if 0 <= signal_id < len(signals):
        sig = signals[signal_id]
        
        # Получаем renderer для пользователя с учетом его уровня интерфейса
        from src.delivery.telegram.user_context import UserContextAdapter
        
        async with get_async_session() as session:
            repo = UserRepository(session)
            user = await repo.get_by_tg_id(update.effective_user.id)
            if not user:
                await query.edit_message_text(
                    "❌ Пользователь не найден.",
                    parse_mode=ParseMode.MARKDOWN,
                    reply_markup=get_back_to_menu_keyboard(),
                )
                return
        
        renderer = await UserContextAdapter.get_renderer_for_user(user.id)
        text = renderer(
            signal=sig,
            context=sig.decision_context,
            explanation=sig.explanation,
        )
        
        await query.edit_message_text(
            text,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=get_signal_details_keyboard(sig.symbol, sig.timeframe),
        )
    else:
        await query.edit_message_text(
            "❌ Сигнал не найден.",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=get_back_to_menu_keyboard(),
        )


async def callback_signal_follow(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик кнопки 'Я вошёл' (FOLLOW)."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    await query.answer()

    signal_id_str = query.data.replace(CallbackData.SIGNAL_FOLLOW, "")
    try:
        signal_id = int(signal_id_str)
    except ValueError:
        await query.answer("❌ Неверный ID сигнала", show_alert=True)
        return

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            await query.answer("❌ Пользователь не найден", show_alert=True)
            return

        action_repo = UserSignalActionRepository(session)
        await action_repo.create_action(
            user_id=user.id,
            signal_id=signal_id,
            action="FOLLOW",
        )
        await session.commit()

    await query.answer("✅ Сигнал отмечен как 'Я вошёл'")


async def callback_signal_ignore(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик кнопки 'Пропустить' (IGNORE)."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    await query.answer()

    signal_id_str = query.data.replace(CallbackData.SIGNAL_IGNORE, "")
    try:
        signal_id = int(signal_id_str)
    except ValueError:
        await query.answer("❌ Неверный ID сигнала", show_alert=True)
        return

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            await query.answer("❌ Пользователь не найден", show_alert=True)
            return

        action_repo = UserSignalActionRepository(session)
        await action_repo.create_action(
            user_id=user.id,
            signal_id=signal_id,
            action="IGNORE",
        )
        await session.commit()

    await query.answer("❌ Сигнал пропущен")


async def callback_signal_disable_symbol(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Отключить уведомления для символа (mute)."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    await query.answer()

    symbol = query.data.replace(CallbackData.SIGNAL_DISABLE_SYMBOL, "")

    async with get_async_session() as session:
        repo = UserRepository(session)
        await repo.set_subscription_enabled(update.effective_user.id, symbol, is_enabled=False)

    await query.edit_message_text(
        format_symbol_muted(symbol),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_back_to_menu_keyboard(),
    )


async def callback_signal_follow(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик кнопки 'Я вошёл' (FOLLOW)."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    await query.answer()

    signal_id_str = query.data.replace(CallbackData.SIGNAL_FOLLOW, "")
    try:
        signal_id = int(signal_id_str)
    except ValueError:
        await query.edit_message_text("❌ Неверный ID сигнала")
        return

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            await query.edit_message_text("❌ Пользователь не найден")
            return

        action_repo = UserSignalActionRepository(session)
        await action_repo.create_action(
            user_id=user.id,
            signal_id=signal_id,
            action="FOLLOW",
        )
        await session.commit()

    await query.answer("✅ Сигнал отмечен как 'Я вошёл'")


async def callback_signal_ignore(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик кнопки 'Пропустить' (IGNORE)."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    await query.answer()

    signal_id_str = query.data.replace(CallbackData.SIGNAL_IGNORE, "")
    try:
        signal_id = int(signal_id_str)
    except ValueError:
        await query.edit_message_text("❌ Неверный ID сигнала")
        return

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user:
            await query.edit_message_text("❌ Пользователь не найден")
            return

        action_repo = UserSignalActionRepository(session)
        await action_repo.create_action(
            user_id=user.id,
            signal_id=signal_id,
            action="IGNORE",
        )
        await session.commit()

    await query.answer("❌ Сигнал пропущен")


async def callback_signal_disable_tf(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Убрать таймфрейм из настроек пользователя."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    await query.answer()

    tf_to_remove = query.data.replace(CallbackData.SIGNAL_DISABLE_TF, "")

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user or not user.settings:
            await query.edit_message_text(
                "❌ Пользователь не найден.",
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=get_back_to_menu_keyboard(),
            )
            return

        current_tfs = list(user.settings.timeframes)
        if tf_to_remove in current_tfs:
            current_tfs.remove(tf_to_remove)
            if current_tfs:
                await repo.update_settings(update.effective_user.id, timeframes=current_tfs)
                await query.edit_message_text(
                    format_tf_disabled(tf_to_remove),
                    parse_mode=ParseMode.MARKDOWN,
                    reply_markup=get_back_to_menu_keyboard(),
                )
            else:
                await query.edit_message_text(
                    "❌ Нельзя удалить последний таймфрейм.",
                    parse_mode=ParseMode.MARKDOWN,
                    reply_markup=get_back_to_menu_keyboard(),
                )
        else:
            await query.edit_message_text(
                f"⚠️ Таймфрейм `{tf_to_remove}` уже отключён.",
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=get_back_to_menu_keyboard(),
            )


async def callback_quick_lower_conf(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Быстро понизить порог confidence на 5%."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user or not user.settings:
            return

        current = user.settings.confidence_threshold
        new_value = max(0.45, current - 0.05)  # Минимум 45%

        await repo.update_settings(update.effective_user.id, confidence_threshold=new_value)

    await query.edit_message_text(
        f"✅ Порог Confidence понижен: `{current:.0%}` → `{new_value:.0%}`\n\n"
        f"Теперь попробуйте снова запустить сканирование.",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_main_menu_keyboard(),
    )


async def callback_quick_lower_rr(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Быстро понизить min R:R на 0.5."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    async with get_async_session() as session:
        repo = UserRepository(session)
        user = await repo.get_by_tg_id(update.effective_user.id)
        if not user or not user.settings:
            return

        current = user.settings.min_rr
        new_value = max(1.0, current - 0.5)  # Минимум 1.0

        await repo.update_settings(update.effective_user.id, min_rr=new_value)

    await query.edit_message_text(
        f"✅ Порог Min R:R понижен: `{current:.1f}` → `{new_value:.1f}`\n\n"
        f"Теперь попробуйте снова запустить сканирование.",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_main_menu_keyboard(),
    )

