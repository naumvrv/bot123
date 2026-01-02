"""
Инициализация и запуск Telegram бота.
"""
from __future__ import annotations

from telegram import Update
from telegram.error import BadRequest
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from src.config import get_logger, get_settings
from src.delivery.telegram.handlers import (
    callback_confidence_select,
    callback_exchange_select,
    callback_filter_confidence,
    callback_filter_min_rr,
    callback_frequency_select,
    callback_help,
    callback_last_signals,
    callback_market_select,
    callback_menu,
    callback_min_rr_select,
    callback_mode_level_select,
    callback_mode_select,
    callback_page,
    callback_quick_lower_conf,
    callback_quick_lower_rr,
    callback_regime_toggle,
    callback_remove_symbol,
    callback_scan_by_tf,
    callback_scan_more,
    callback_scan_now,
    callback_settings,
    callback_settings_exchange,
    callback_settings_filters,
    callback_settings_frequency,
    callback_settings_interface_level,
    callback_settings_market,
    callback_settings_mode,
    callback_settings_timeframes,
    callback_signal_details,
    callback_signal_disable_symbol,
    callback_signal_disable_tf,
    callback_signal_follow,
    callback_signal_ignore,
    callback_stats,
    callback_sub_add,
    callback_sub_auto_toggle,
    callback_sub_top_n,
    callback_sub_watchlist,
    callback_subscriptions,
    callback_tf_save,
    callback_tf_toggle,
    callback_topn_select,
    cmd_help,
    cmd_menu,
    cmd_mode,
    cmd_my_stats,
    cmd_scan,
    cmd_settings,
    cmd_start,
    handle_symbol_input,
)
from src.delivery.telegram.handlers_admin import (
    cmd_calibrate_now,
    cmd_calibration_report,
)
from src.delivery.telegram.keyboards import CallbackData

logger = get_logger(__name__)


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Глобальный обработчик ошибок Telegram бота."""
    if isinstance(context.error, BadRequest):
        error_msg = str(context.error)
        # Игнорируем ошибки устаревших callback queries
        if "query is too old" in error_msg.lower() or "query id is invalid" in error_msg.lower():
            logger.warning(f"Ignored old callback query: {error_msg}")
            return
    
    # Логируем остальные ошибки
    logger.error(f"Telegram bot error: {context.error}", exc_info=context.error)


def create_bot() -> Application:
    """Создать и настроить Telegram бота."""
    settings = get_settings()

    app = Application.builder().token(settings.telegram_token).build()

    # Команды
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("menu", cmd_menu))
    app.add_handler(CommandHandler("settings", cmd_settings))
    app.add_handler(CommandHandler("mode", cmd_mode))
    app.add_handler(CommandHandler("my_stats", cmd_my_stats))
    app.add_handler(CommandHandler("scan", cmd_scan))
    app.add_handler(CommandHandler("help", cmd_help))

    # Админ-команды (калибровка и статистика)
    app.add_handler(CommandHandler("calibration", cmd_calibration_report))
    app.add_handler(CommandHandler("calibrate_now", cmd_calibrate_now))

    # Callback handlers - главное меню
    app.add_handler(CallbackQueryHandler(callback_menu, pattern=f"^{CallbackData.MENU}$"))
    app.add_handler(CallbackQueryHandler(callback_scan_now, pattern=f"^{CallbackData.SCAN_NOW}$"))
    app.add_handler(
        CallbackQueryHandler(callback_subscriptions, pattern=f"^{CallbackData.SUBSCRIPTIONS}$")
    )
    app.add_handler(CallbackQueryHandler(callback_settings, pattern=f"^{CallbackData.SETTINGS}$"))
    app.add_handler(
        CallbackQueryHandler(callback_last_signals, pattern=f"^{CallbackData.LAST_SIGNALS}$")
    )
    app.add_handler(CallbackQueryHandler(callback_stats, pattern=f"^{CallbackData.STATS}$"))
    app.add_handler(CallbackQueryHandler(callback_help, pattern=f"^{CallbackData.HELP}$"))

    # Callback handlers - настройки
    app.add_handler(
        CallbackQueryHandler(
            callback_settings_exchange, pattern=f"^{CallbackData.SETTINGS_EXCHANGE}$"
        )
    )
    app.add_handler(
        CallbackQueryHandler(callback_settings_market, pattern=f"^{CallbackData.SETTINGS_MARKET}$")
    )
    app.add_handler(
        CallbackQueryHandler(callback_settings_mode, pattern=f"^{CallbackData.SETTINGS_MODE}$")
    )
    app.add_handler(
        CallbackQueryHandler(
            callback_settings_timeframes, pattern=f"^{CallbackData.SETTINGS_TIMEFRAMES}$"
        )
    )
    app.add_handler(
        CallbackQueryHandler(
            callback_settings_frequency, pattern=f"^{CallbackData.SETTINGS_FREQUENCY}$"
        )
    )
    app.add_handler(
        CallbackQueryHandler(callback_settings_filters, pattern=f"^{CallbackData.SETTINGS_FILTERS}$")
    )
    app.add_handler(
        CallbackQueryHandler(
            callback_settings_interface_level, pattern=f"^{CallbackData.SETTINGS_INTERFACE_LEVEL}$"
        )
    )
    app.add_handler(
        CallbackQueryHandler(callback_settings, pattern=f"^{CallbackData.SETTINGS_BACK}$")
    )

    # Callback handlers - выбор биржи
    app.add_handler(
        CallbackQueryHandler(callback_exchange_select, pattern=f"^{CallbackData.EXCHANGE_PREFIX}")
    )

    # Callback handlers - выбор рынка
    app.add_handler(
        CallbackQueryHandler(callback_market_select, pattern=f"^{CallbackData.MARKET_PREFIX}")
    )

    # Callback handlers - режим отбора
    app.add_handler(
        CallbackQueryHandler(callback_mode_select, pattern=f"^{CallbackData.MODE_PREFIX}")
    )

    # Callback handlers - уровень интерфейса
    app.add_handler(
        CallbackQueryHandler(
            callback_mode_level_select, pattern=f"^{CallbackData.MODE_LEVEL_PREFIX}"
        )
    )

    # Callback handlers - таймфреймы
    app.add_handler(
        CallbackQueryHandler(callback_tf_toggle, pattern=f"^{CallbackData.TF_PREFIX}(?!save)")
    )
    app.add_handler(CallbackQueryHandler(callback_tf_save, pattern=f"^{CallbackData.TF_SAVE}$"))

    # Callback handlers - частота
    app.add_handler(
        CallbackQueryHandler(callback_frequency_select, pattern=f"^{CallbackData.FREQ_PREFIX}")
    )

    # Callback handlers - фильтры
    app.add_handler(
        CallbackQueryHandler(
            callback_filter_confidence, pattern=f"^{CallbackData.FILTER_CONFIDENCE}$"
        )
    )
    app.add_handler(
        CallbackQueryHandler(callback_filter_min_rr, pattern=f"^{CallbackData.FILTER_MIN_RR}$")
    )
    app.add_handler(
        CallbackQueryHandler(callback_regime_toggle, pattern=f"^{CallbackData.REGIME_TOGGLE}$")
    )
    app.add_handler(
        CallbackQueryHandler(callback_settings_filters, pattern=f"^{CallbackData.FILTER_BACK}$")
    )

    # Callback handlers - confidence
    app.add_handler(
        CallbackQueryHandler(callback_confidence_select, pattern=f"^{CallbackData.CONF_PREFIX}")
    )

    # Callback handlers - min RR
    app.add_handler(
        CallbackQueryHandler(callback_min_rr_select, pattern=f"^{CallbackData.RR_PREFIX}")
    )

    # Callback handlers - подписки
    app.add_handler(
        CallbackQueryHandler(callback_sub_auto_toggle, pattern=f"^{CallbackData.SUB_AUTO_TOGGLE}$")
    )
    app.add_handler(
        CallbackQueryHandler(callback_sub_top_n, pattern=f"^{CallbackData.SUB_TOP_N}$")
    )
    app.add_handler(
        CallbackQueryHandler(callback_sub_watchlist, pattern=f"^{CallbackData.SUB_WATCHLIST}$")
    )
    app.add_handler(CallbackQueryHandler(callback_sub_add, pattern=f"^{CallbackData.SUB_ADD}$"))
    app.add_handler(
        CallbackQueryHandler(callback_subscriptions, pattern=f"^{CallbackData.SUB_BACK}$")
    )

    # Callback handlers - Top N
    app.add_handler(
        CallbackQueryHandler(callback_topn_select, pattern=f"^{CallbackData.TOPN_PREFIX}")
    )

    # Callback handlers - watchlist
    app.add_handler(
        CallbackQueryHandler(callback_remove_symbol, pattern=f"^{CallbackData.REMOVE_PREFIX}")
    )
    app.add_handler(CallbackQueryHandler(callback_page, pattern=f"^{CallbackData.PAGE_PREFIX}"))

    # Callback handlers - scan results
    app.add_handler(
        CallbackQueryHandler(callback_scan_more, pattern=f"^{CallbackData.SCAN_MORE}$")
    )
    app.add_handler(
        CallbackQueryHandler(callback_scan_by_tf, pattern=f"^{CallbackData.SCAN_BY_TF}$")
    )

    # Callback handlers - quick actions (при 0 сигналов)
    app.add_handler(
        CallbackQueryHandler(callback_quick_lower_conf, pattern=f"^{CallbackData.QUICK_LOWER_CONF}$")
    )
    app.add_handler(
        CallbackQueryHandler(callback_quick_lower_rr, pattern=f"^{CallbackData.QUICK_LOWER_RR}$")
    )

    # Callback handlers - signal actions
    app.add_handler(
        CallbackQueryHandler(callback_signal_details, pattern=f"^{CallbackData.SIGNAL_DETAILS}")
    )
    app.add_handler(
        CallbackQueryHandler(callback_signal_disable_symbol, pattern=f"^{CallbackData.SIGNAL_DISABLE_SYMBOL}")
    )
    app.add_handler(
        CallbackQueryHandler(callback_signal_disable_tf, pattern=f"^{CallbackData.SIGNAL_DISABLE_TF}")
    )
    app.add_handler(
        CallbackQueryHandler(callback_signal_follow, pattern=f"^{CallbackData.SIGNAL_FOLLOW}")
    )
    app.add_handler(
        CallbackQueryHandler(callback_signal_ignore, pattern=f"^{CallbackData.SIGNAL_IGNORE}")
    )

    # Message handler для ввода символа
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_symbol_input))

    # Error handler
    app.add_error_handler(error_handler)

    logger.info("Telegram bot configured")

    return app


async def run_bot() -> None:
    """Запустить бота в режиме polling."""
    app = create_bot()

    logger.info("Starting Telegram bot polling...")

    await app.initialize()
    await app.start()
    await app.updater.start_polling(drop_pending_updates=True)

    logger.info("Telegram bot started")


async def stop_bot(app: Application) -> None:
    """Остановить бота."""
    logger.info("Stopping Telegram bot...")

    await app.updater.stop()
    await app.stop()
    await app.shutdown()

    logger.info("Telegram bot stopped")

