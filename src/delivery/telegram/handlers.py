"""
Обработчики команд и callback'ов Telegram.
"""
from __future__ import annotations

import asyncio
from datetime import UTC

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from src.app.services.dto import (
    AddSubscriptionRequest,
    AddWatchlistSymbolRequest,
    GetSettingsRequest,
    GetSubscriptionsRequest,
    GetUserProfileRequest,
    GetWatchlistRequest,
    RegisterUserRequest,
    RemoveSubscriptionRequest,
    RemoveWatchlistSymbolRequest,
    ScanRequest,
    SetWatchlistActivityRequest,
    UpdateSettingsRequest,
    UpdateWatchlistTimeframesRequest,
)
from src.app.services.dto import GetUserStatsRequest
from src.app.services.scan import ScanService
from src.app.services.settings import SettingsService
from src.app.services.stats import StatsService
from src.app.services.subscription import SubscriptionService
from src.app.services.subscription.level_service import SubscriptionLevelService
from src.app.services.user import UserService
from src.app.services.watchlist import WatchlistService
from src.config import Exchange, FrequencyProfile, MarketType, SelectionMode, SubscriptionLevel, get_logger
from src.common.logging import bind_request_id
from src.delivery.telegram.formatters import (
    format_faq,
    format_help,
    format_main_menu,
    format_onboarding_main_idea,
    format_onboarding_what_does_naum,
    format_onboarding_what_naum_doesnt_do,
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
    format_welcome,
)
from src.delivery.telegram.keyboards import (
    CallbackData,
    get_acceptance_keyboard,
    get_analysis_mode_keyboard,
    get_back_to_menu_keyboard,
    get_confidence_keyboard,
    get_exchange_keyboard,
    get_filters_keyboard,
    get_frequency_keyboard,
    get_level_selection_keyboard,
    get_main_menu_keyboard,
    get_market_keyboard,
    get_min_rr_keyboard,
    get_mode_keyboard,
    get_mode_selection_keyboard,
    get_onboarding_finish_keyboard,
    get_onboarding_next_keyboard,
    get_onboarding_start_keyboard,
    get_scan_by_tf_keyboard,
    get_scan_no_signals_keyboard,
    get_scan_pair_keyboard,
    get_scan_results_keyboard,
    get_settings_keyboard,
    get_signal_details_keyboard,
    get_subscriptions_keyboard,
    get_timeframes_keyboard,
    get_top_n_keyboard,
    get_watchlist_keyboard,
    get_watchlist_management_keyboard,
    get_watchlist_symbols_keyboard,
)
from src.app.services.profile import ProfileService
from src.app.services.profile.profile_service import (
# Level Up: Legal
from src.level_up.legal import AcceptanceFlow, Disclaimers
    GetProfileRequest,
    UpdateProfileRequest,
)
from src.app.services.signal import SignalService
from src.app.services.signal.signal_service import (
    GetSignalsHistoryRequest,
    RecordSignalActionRequest,
    SaveSignalRequest,
)

logger = get_logger(__name__)


# ==================== Состояния для ConversationHandler ====================
class States:
    WAITING_SYMBOL = "waiting_symbol"
    WAITING_WATCHLIST_SYMBOL = "waiting_watchlist_symbol"
    WAITING_SCAN_PAIR = "waiting_scan_pair"


# ==================== Команды ====================


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Обработчик команды /start.
    
    Регистрирует нового пользователя или возвращает существующего.
    Проверяет acceptance и показывает onboarding для новичков.
    Показывает главное меню с учетом уровня интерфейса пользователя.
    """
    # Bind request_id для трассировки
    request_id = f"tg:{update.update_id}" if update and update.update_id else "tg:unknown"
    
    with bind_request_id(request_id):
        if not update.effective_user or not update.message:
            logger.warning("cmd_start: Missing effective_user or message")
            return

        tg_user = update.effective_user
        logger.info(f"Processing /start for user {tg_user.id} (@{tg_user.username})")

        # Используем UserService для регистрации
        user_service = UserService()
        register_request = RegisterUserRequest(
            tg_user_id=tg_user.id,
            username=tg_user.username,
            first_name=tg_user.first_name,
            last_name=tg_user.last_name,
        )
        register_response = await user_service.register_user(register_request)

        if not register_response.success:
            logger.error(f"Failed to register user {tg_user.id}: {register_response.error}")
            await update.message.reply_text("❌ Ошибка при регистрации. Попробуйте позже.")
            return

        if register_response.is_new_user:
            logger.info(f"New user registered: {tg_user.id} (@{tg_user.username})")

        # Проверяем acceptance из БД
        acceptance_flow = AcceptanceFlow()
        acceptance_status = await acceptance_flow.check_acceptance(tg_user.id)
        
        if not acceptance_status.accepted:
            # Показываем acceptance screen
            acceptance_text = acceptance_flow.get_acceptance_message()
            
            await update.message.reply_text(
                acceptance_text,
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=get_acceptance_keyboard(),
            )
            return

        # Получаем настройки через SettingsService
        settings_service = SettingsService()
        settings_response = await settings_service.get_settings(
            GetSettingsRequest(user_id=tg_user.id)
        )

        if not settings_response.success or not settings_response.settings:
            logger.error(f"Failed to get settings for user {tg_user.id}")
            await update.message.reply_text("❌ Ошибка при получении настроек. Попробуйте позже.")
            return

        # Получаем профиль для уровня интерфейса
        profile_response = await user_service.get_user_profile(
            GetUserProfileRequest(user_id=tg_user.id)
        )

        interface_level = profile_response.interface_level if profile_response.success else "beginner"
        profile = profile_response.profile if profile_response.success else None
        
        # Проверяем onboarding для новичков (из БД)
        onboarding_completed = profile.onboarding_completed_at is not None if profile else False
        
        if interface_level == "beginner" and not onboarding_completed:
            # Показываем welcome и предлагаем onboarding
            welcome_text = format_welcome()
            
            await update.message.reply_text(
                welcome_text,
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=get_level_selection_keyboard(),
            )
            return

        # Показываем главное меню
        text = format_main_menu(settings_response.settings, interface_level=interface_level)

        logger.info(f"Sending response to user {tg_user.id}")
        await update.message.reply_text(
            text,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=get_main_menu_keyboard(),
        )
        logger.info(f"Successfully sent /start response to user {tg_user.id}")


async def cmd_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик /menu."""
    if not update.effective_user or not update.message:
        return

    # Получаем настройки через SettingsService
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )

    if not settings_response.success or not settings_response.settings:
        await update.message.reply_text("Сначала выполните /start")
        return

    # Получаем профиль через UserService
    user_service = UserService()
    profile_response = await user_service.get_user_profile(
        GetUserProfileRequest(user_id=update.effective_user.id)
    )

    if not profile_response.success:
        await update.message.reply_text("Сначала выполните /start")
        return

    text = format_main_menu(settings_response.settings, interface_level=profile_response.interface_level)

    await update.message.reply_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_main_menu_keyboard(),
    )


async def cmd_settings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик /settings."""
    if not update.effective_user or not update.message:
        return

    # Получаем настройки через SettingsService
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )

    if not settings_response.success or not settings_response.settings:
        await update.message.reply_text("❌ Ошибка при получении настроек. Сначала выполните /start")
        return

    text = format_settings_menu(settings_response.settings)

    await update.message.reply_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_settings_keyboard(),
    )


async def cmd_my_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик /my_stats — персональная статистика пользователя."""
    if not update.effective_user or not update.message:
        return

    # Получаем статистику через StatsService
    stats_service = StatsService()
    stats_response = await stats_service.get_user_stats(
        GetUserStatsRequest(user_id=update.effective_user.id)
    )

    if not stats_response.success or not stats_response.stats:
        await update.message.reply_text("❌ Ошибка при получении статистики. Сначала выполните /start")
        return

    stats = stats_response.stats

    # Форматируем статистику
    text = format_user_stats(
        total_received=stats.total_received,
        total_used=stats.total_used,
        tp_count=stats.tp_count,
        sl_count=stats.sl_count,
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

    # Получаем профиль через UserService
    user_service = UserService()
    profile_response = await user_service.get_user_profile(
        GetUserProfileRequest(user_id=update.effective_user.id)
    )

    if not profile_response.success:
        await update.message.reply_text("Сначала выполните /start")
        return

    current_level = profile_response.interface_level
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
    """
    Обработчик команды /scan.
    
    Запускает полное сканирование рынка согласно настройкам пользователя.
    Использует ScanService для выполнения сканирования.
    """
    # Bind request_id для трассировки сканирования
    request_id = f"tg:{update.update_id}" if update and update.update_id else "tg:scan"
    
    with bind_request_id(request_id):
        if not update.effective_user or not update.message:
            return

        # Получаем настройки через SettingsService
        settings_service = SettingsService()
        settings_response = await settings_service.get_settings(
            GetSettingsRequest(user_id=update.effective_user.id)
        )

        if not settings_response.success or not settings_response.settings:
            await update.message.reply_text("❌ Ошибка при получении настроек. Сначала выполните /start")
            return

        settings_dto = settings_response.settings

        # Проверяем subscription level для доступа к рынкам
        profile_service = ProfileService()
        profile_response = await profile_service.get_profile(
            GetProfileRequest(user_id=update.effective_user.id)
        )
        subscription_level_str = (
            profile_response.profile.subscription_level 
            if profile_response.success and profile_response.profile 
            else "free"
        )
        subscription_level = SubscriptionLevel(subscription_level_str)
        
        # Проверяем доступ к рынку
        if not SubscriptionLevelService.is_market_allowed(subscription_level, settings_dto.market_type):
            market_names = {
                MarketType.SPOT: "спот",
                MarketType.USDT_M: "фьючерсы USDT-M",
                MarketType.PERPETUAL: "перпетуальные контракты",
                MarketType.COIN_M: "фьючерсы COIN-M",
            }
            await update.message.reply_text(
                f"❌ Доступ к рынку {market_names.get(settings_dto.market_type, settings_dto.market_type.value)} "
                f"требует подписки PREMIUM или PRO.\n\n"
                f"Текущий уровень: {subscription_level.value.upper()}",
                parse_mode=ParseMode.MARKDOWN,
            )
            return

        # Показываем начальный прогресс
        msg = await update.message.reply_text(
            "🔍 *Сканирование...*\n\n⏳ Получение инструментов...",
            parse_mode=ParseMode.MARKDOWN,
        )

        # Используем ScanService для выполнения сканирования
        scan_service = ScanService()
        scan_request = ScanRequest(
            user_id=update.effective_user.id,
            exchange=settings_dto.exchange,
            market_type=settings_dto.market_type,
            mode=settings_dto.selection_mode,
            timeframes=settings_dto.timeframes,
            top_n=settings_dto.top_n,
            confidence_threshold=settings_dto.confidence_threshold,
            min_rr=settings_dto.min_rr,
            regime_filter_enabled=settings_dto.regime_filter_enabled,
            request_id=request_id,
        )

        try:
            # Выполняем сканирование с таймаутом
            scan_response = await asyncio.wait_for(
                scan_service.scan_market(scan_request),
                timeout=300.0,
            )

            if not scan_response.success:
                await msg.edit_text(
                    f"❌ *Ошибка сканирования*\n\n{scan_response.error or 'Неизвестная ошибка'}",
                    parse_mode=ParseMode.MARKDOWN,
                    reply_markup=get_back_to_menu_keyboard(),
                )
                return

            # Сохраняем сигналы через SignalService
            if scan_response.signals:
                from src.config import RegimeTrend, RegimeVolatility
                from decimal import Decimal
                
                signal_service = SignalService()
                
                for signal_dto in scan_response.signals:
                    try:
                        # Преобразуем строки regime в enum
                        regime_trend = RegimeTrend.UNKNOWN
                        regime_volatility = RegimeVolatility.UNKNOWN
                        
                        if signal_dto.regime_trend:
                            try:
                                regime_trend = RegimeTrend(signal_dto.regime_trend)
                            except (ValueError, AttributeError):
                                pass
                        
                        if signal_dto.regime_volatility:
                            try:
                                regime_volatility = RegimeVolatility(signal_dto.regime_volatility)
                            except (ValueError, AttributeError):
                                pass
                        
                        # Сохраняем через сервис
                        await signal_service.save_signal(
                            SaveSignalRequest(
                                exchange=scan_request.exchange,
                                market_type=scan_request.market_type,
                                symbol=signal_dto.symbol,
                                timeframe=signal_dto.timeframe,
                                direction=signal_dto.direction,
                                entry_price=Decimal(str(signal_dto.entry_price)),
                                entry_zone_low=Decimal(str(signal_dto.entry_zone_low)),
                                entry_zone_high=Decimal(str(signal_dto.entry_zone_high)),
                                stop_loss=Decimal(str(signal_dto.stop_loss)),
                                tp1=Decimal(str(signal_dto.tp1)),
                                tp2=Decimal(str(signal_dto.tp2 or signal_dto.tp1)),
                                tp3=Decimal(str(signal_dto.tp3 or signal_dto.tp1)),
                                risk_reward=signal_dto.risk_reward,
                                confidence=signal_dto.confidence,
                                regime_trend=regime_trend,
                                regime_volatility=regime_volatility,
                                reason=signal_dto.reason,
                                model_version=signal_dto.model_version or "unknown",
                                features_snapshot=None,
                            )
                        )
                    except Exception as e:
                        logger.error(f"Failed to save signal {signal_dto.symbol} {signal_dto.timeframe} to DB: {e}")

            # Преобразуем ScanResponse в ScanSummary для форматтеров
            # (временное решение, пока форматтеры не обновлены)
            from src.app.services.manual_scan import ScanSummary
            summary = ScanSummary()
            summary.signals = []  # Будет заполнено из scan_response.signals если нужно
            summary.stats_total = {
                "buy": sum(1 for s in scan_response.signals if s.direction.value == "BUY"),
                "sell": sum(1 for s in scan_response.signals if s.direction.value == "SELL"),
                "hold": 0,
            }
            summary.duration_seconds = scan_response.summary.duration_seconds

            # Получаем уровень интерфейса пользователя
            user_service = UserService()
            profile_response = await user_service.get_user_profile(
                GetUserProfileRequest(user_id=update.effective_user.id)
            )
            user_level = profile_response.interface_level if profile_response.success else "beginner"
            show_confidence = user_level != "beginner"

            if not scan_response.signals:
                # Преобразуем summary для форматтера (временное решение)
                result_text = f"🔍 *Результаты сканирования*\n\n"
                result_text += f"📊 Сигналов найдено: `0`\n"
                result_text += f"⏱ Время выполнения: `{scan_response.summary.duration_seconds:.1f}s`\n\n"
                result_text += format_scan_debug_explain(summary, settings_dto.confidence_threshold)

                await msg.edit_text(
                    result_text,
                    parse_mode=ParseMode.MARKDOWN,
                    reply_markup=get_scan_no_signals_keyboard(),
                )
            else:
                # Форматируем результаты
                result_text = f"🔍 *Результаты сканирования*\n\n"
                result_text += f"📊 Сигналов найдено: `{len(scan_response.signals)}`\n"
                result_text += f"⏱ Время выполнения: `{scan_response.summary.duration_seconds:.1f}s`\n\n"
                
                # Показываем первые сигналы
                for i, signal in enumerate(scan_response.signals[:5], 1):
                    result_text += f"{i}. {signal.symbol} ({signal.timeframe})\n"
                    if show_confidence:
                        result_text += f"   Confidence: {signal.confidence:.0%}\n"
                    result_text += f"   Direction: {signal.direction.value}\n\n"

                await msg.edit_text(
                    result_text,
                    parse_mode=ParseMode.MARKDOWN,
                    reply_markup=get_scan_results_keyboard(),
                )

        except asyncio.TimeoutError:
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


async def cmd_analysis_mode(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик /analysis_mode — выбор режима анализа."""
    if not update.effective_user or not update.message:
        return

    profile_service = ProfileService()
    profile_response = await profile_service.get_profile(
        GetProfileRequest(user_id=update.effective_user.id)
    )
    
    if not profile_response.success or not profile_response.profile:
        await update.message.reply_text("Сначала выполните /start")
        return

    current_mode = profile_response.profile.analysis_mode
    mode_names = {
        "market_scan": "📊 Весь рынок",
        "watchlist": "⭐ Выбранные пары",
        "both": "🔄 Оба режима",
    }
    current_name = mode_names.get(current_mode, current_mode)

    text = (
        f"🎯 *Выбор режима анализа*\n\n"
        f"Текущий режим: *{current_name}*\n\n"
        f"Выберите режим анализа:\n\n"
        f"📊 *Весь рынок* — сканирование top-N инструментов\n"
        f"⭐ *Выбранные пары* — анализ только watchlist\n"
        f"🔄 *Оба режима* — получать сигналы из обоих источников"
    )

    await update.message.reply_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_analysis_mode_keyboard(),
    )


async def cmd_watchlist(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик /watchlist — управление watchlist."""
    if not update.effective_user or not update.message:
        return

    # Получаем watchlist через WatchlistService
    watchlist_service = WatchlistService()
    watchlist_response = await watchlist_service.get_watchlist(
        GetWatchlistRequest(user_id=update.effective_user.id)
    )

    if not watchlist_response.success:
        await update.message.reply_text("❌ Ошибка при получении watchlist. Сначала выполните /start")
        return

    # Если watchlist не существует, создаем пустой
    if not watchlist_response.watchlist:
        symbols_count = 0
        is_active = True
        timeframes = []
    else:
        watchlist = watchlist_response.watchlist
        symbols_count = len(watchlist.symbols)
        is_active = watchlist.is_active
        timeframes = watchlist.timeframes

    status_text = "🟢 Включено" if is_active else "🔴 Выключено"

    text = (
        f"⭐ *Watchlist*\n\n"
        f"Статус: {status_text}\n"
        f"Пар в списке: {symbols_count}\n"
        f"Таймфреймы: {', '.join(timeframes) if timeframes else 'Все'}\n\n"
        f"Выберите действие:"
    )

    await update.message.reply_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_watchlist_management_keyboard(is_active),
    )


async def cmd_scan_pair(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик /scan_pair — сканирование одной пары."""
    if not update.effective_user or not update.message:
        return

    # Проверяем, есть ли аргумент команды
    if not update.message.text or len(update.message.text.split()) < 2:
        await update.message.reply_text(
            "📊 *Сканирование пары*\n\n"
            "Использование: `/scan_pair ETH` или `/scan_pair BTC/USDT`\n\n"
            "Введите символ для анализа:",
            parse_mode=ParseMode.MARKDOWN,
        )
        context.user_data["state"] = States.WAITING_SCAN_PAIR
        return

    # Извлекаем символ из команды
    symbol = update.message.text.split(maxsplit=1)[1].strip().upper()
    
    # Нормализуем формат
    if "/" not in symbol:
        for quote in ["USDT", "BTC", "ETH", "BUSD"]:
            if symbol.endswith(quote):
                symbol = f"{symbol[:-len(quote)]}/{quote}"
                break
        else:
            # Если не нашли quote, добавляем /USDT по умолчанию
            symbol = f"{symbol}/USDT"

    await _perform_scan_pair(update, context, symbol)


async def _perform_scan_pair(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    symbol: str,
) -> None:
    """Выполнить сканирование пары."""
    if not update.message or not update.effective_user:
        return

    # Получаем настройки через SettingsService
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )
    
    if not settings_response.success or not settings_response.settings:
        await update.message.reply_text("Сначала выполните /start")
        return

    settings_dto = settings_response.settings
    
    # Получаем профиль для renderer
    profile_service = ProfileService()
    profile_response = await profile_service.get_profile(
        GetProfileRequest(user_id=update.effective_user.id)
    )
    
    user_id = profile_response.profile.user_id if profile_response.success and profile_response.profile else 0

    # Показываем прогресс
    msg = await update.message.reply_text(
        f"🔍 *Сканирование {symbol}...*\n\n⏳ Анализ...",
        parse_mode=ParseMode.MARKDOWN,
    )

    from src.app.services.manual_scan import ManualScanService
    from src.data.collectors import get_collector
    from src.strategy.ml_engine import FeatureBuilder
    from src.signals.generator import SignalGenerator
    from src.signals.validator import SignalValidator

    try:
        service = ManualScanService()
        
        # Используем первый таймфрейм из настроек или "1h" по умолчанию
        timeframe = settings_dto.timeframes[0] if settings_dto.timeframes else "1h"

        # Создаём необходимые компоненты
        collector = get_collector(settings_dto.exchange)
        feature_builder = FeatureBuilder()
        generator = SignalGenerator(service.model) if service.model else None
        validator = SignalValidator(
            confidence_threshold=settings_dto.confidence_threshold,
            min_rr=settings_dto.min_rr,
            regime_filter_enabled=settings_dto.regime_filter_enabled,
        )

        if not generator:
            await msg.edit_text(
                "❌ *Ошибка*\n\nML модель не загружена",
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=get_back_to_menu_keyboard(),
            )
            return

        # Выполняем сканирование одной пары
        result = await service._scan_single_symbol(
            symbol=symbol,
            timeframe=timeframe,
            exchange=settings_dto.exchange,
            market_type=settings_dto.market_type,
            collector=collector,
            feature_builder=feature_builder,
            generator=generator,
            validator=validator,
            semaphore=asyncio.Semaphore(1),
        )

        # Получаем renderer для пользователя
        from src.delivery.telegram.user_context import UserContextAdapter
        renderer = await UserContextAdapter.get_renderer_for_user(user_id)

        if result.signal:
            # Есть сигнал
            message_text = renderer(
                result.signal,
                context=result.signal.decision_context,
                explanation=result.signal.explanation,
                rejection_reasons=result.signal.rejection_reasons,
            )
            
            # Сохраняем сигнал через SignalService
            from decimal import Decimal
            signal_service = SignalService()
            save_response = await signal_service.save_signal(
                SaveSignalRequest(
                    exchange=settings_dto.exchange,
                    market_type=settings_dto.market_type,
                    symbol=symbol,
                    timeframe=timeframe,
                    direction=result.signal.direction,
                    entry_price=Decimal(str(result.signal.entry_price)),
                    entry_zone_low=Decimal(str(result.signal.entry_zone_low)),
                    entry_zone_high=Decimal(str(result.signal.entry_zone_high)),
                    stop_loss=Decimal(str(result.signal.stop_loss)),
                    tp1=Decimal(str(result.signal.tp1)),
                    tp2=Decimal(str(result.signal.tp2)),
                    tp3=Decimal(str(result.signal.tp3)),
                    risk_reward=result.signal.risk_reward,
                    confidence=result.signal.confidence,
                    regime_trend=result.signal.regime.trend,
                    regime_volatility=result.signal.regime.volatility,
                    reason=result.signal.reason,
                    features_snapshot=result.signal.features_snapshot.to_dict() if result.signal.features_snapshot else None,
                    model_version=result.signal.model_version,
                )
            )
            signal_id = save_response.signal_id if save_response.success else None
        else:
            # Нет сигнала
            from src.app.services.manual_scan import ScanResultReason
            if result.reason == ScanResultReason.INSUFFICIENT_DATA:
                message_text = f"❌ *Недостаточно данных*\n\nНе удалось получить данные для {symbol}"
            elif result.reason == ScanResultReason.VALIDATION_FAILED and result.rejection_reasons:
                message_text = f"❌ *Сигнал отклонён*\n\n{', '.join(result.rejection_reasons)}"
            elif result.reason == ScanResultReason.NO_CANDIDATE:
                message_text = f"📊 *{symbol} {timeframe}*\n\nСигнала нет. ML вернул HOLD или низкую уверенность."
            elif result.error_msg:
                message_text = f"❌ *Ошибка*\n\n{result.error_msg}"
            else:
                message_text = f"📊 *{symbol} {timeframe}*\n\nСигнала нет. Рынок во флэте или недостаточная уверенность."
            signal_id = None

        await msg.edit_text(
            message_text,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=get_scan_pair_keyboard(symbol, signal_id),
        )

    except Exception as e:
        logger.exception(f"Scan pair error: {e}")
        await msg.edit_text(
            f"❌ *Ошибка сканирования*\n\n`{str(e)[:200]}`",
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

    # Получаем настройки через SettingsService
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )
    
    if not settings_response.success or not settings_response.settings:
        return

    # Получаем профиль через ProfileService
    profile_service = ProfileService()
    profile_response = await profile_service.get_profile(
        GetProfileRequest(user_id=update.effective_user.id)
    )
    
    interface_level = profile_response.profile.interface_level if profile_response.success and profile_response.profile else "beginner"
    
    text = format_main_menu(settings_response.settings, interface_level=interface_level)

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

    # Получаем настройки через SettingsService
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )
    
    if not settings_response.success or not settings_response.settings:
        return

    text = format_settings_menu(settings_response.settings)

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

    # Получаем настройки через SettingsService
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )

    if not settings_response.success or not settings_response.settings:
        return

    current = settings_response.settings.exchange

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

    # Обновляем настройки через SettingsService
    settings_service = SettingsService()
    update_response = await settings_service.update_settings(
        UpdateSettingsRequest(user_id=update.effective_user.id, exchange=exchange)
    )

    if not update_response.success:
        await query.answer("❌ Ошибка при обновлении настроек", show_alert=True)
        return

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

    # Получаем настройки через SettingsService
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )

    if not settings_response.success or not settings_response.settings:
        return

    current = settings_response.settings.market_type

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

    # Обновляем настройки через SettingsService
    settings_service = SettingsService()
    update_response = await settings_service.update_settings(
        UpdateSettingsRequest(user_id=update.effective_user.id, market_type=market)
    )

    if not update_response.success:
        await query.answer("❌ Ошибка при обновлении настроек", show_alert=True)
        return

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

    # Получаем настройки через SettingsService
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )

    if not settings_response.success or not settings_response.settings:
        return

    current = settings_response.settings.selection_mode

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

    # Обновляем профиль через ProfileService
    profile_service = ProfileService()
    update_response = await profile_service.update_profile(
        UpdateProfileRequest(
            user_id=update.effective_user.id,
            interface_level=selected_level,
        )
    )
    
    if not update_response.success:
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

    # Получаем профиль через ProfileService
    profile_service = ProfileService()
    profile_response = await profile_service.get_profile(
        GetProfileRequest(user_id=update.effective_user.id)
    )
    
    if not profile_response.success or not profile_response.profile:
        return

    current_level = profile_response.profile.interface_level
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

    # Обновляем настройки через SettingsService
    settings_service = SettingsService()
    update_response = await settings_service.update_settings(
        UpdateSettingsRequest(user_id=update.effective_user.id, selection_mode=mode)
    )

    if not update_response.success:
        await query.answer("❌ Ошибка при обновлении настроек", show_alert=True)
        return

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

    # Получаем настройки через SettingsService
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )

    if not settings_response.success or not settings_response.settings:
        return

    selected = settings_response.settings.timeframes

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

    # Обновляем настройки через SettingsService
    settings_service = SettingsService()
    update_response = await settings_service.update_settings(
        UpdateSettingsRequest(user_id=update.effective_user.id, timeframes=selected)
    )

    if not update_response.success:
        await query.answer("❌ Ошибка при обновлении настроек", show_alert=True)
        return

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

    # Получаем настройки через SettingsService
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )

    if not settings_response.success or not settings_response.settings:
        return

    current = settings_response.settings.frequency_profile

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

    # Обновляем настройки через SettingsService
    settings_service = SettingsService()
    update_response = await settings_service.update_settings(
        UpdateSettingsRequest(user_id=update.effective_user.id, frequency_profile=freq)
    )

    if not update_response.success:
        await query.answer("❌ Ошибка при обновлении настроек", show_alert=True)
        return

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

    # Получаем настройки через SettingsService
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )

    if not settings_response.success or not settings_response.settings:
        return

    settings = settings_response.settings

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

    # Получаем настройки через SettingsService
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )

    if not settings_response.success or not settings_response.settings:
        return

    current = settings_response.settings.confidence_threshold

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

    # Обновляем настройки через SettingsService
    settings_service = SettingsService()
    update_response = await settings_service.update_settings(
        UpdateSettingsRequest(user_id=update.effective_user.id, confidence_threshold=value)
    )

    if not update_response.success or not update_response.settings:
        await query.answer("❌ Ошибка при обновлении настроек", show_alert=True)
        return

    settings = update_response.settings

    await query.edit_message_text(
        format_setting_updated("Confidence threshold", f"{value:.0%}"),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_filters_keyboard(
            settings.confidence_threshold,
            settings.min_rr,
            settings.regime_filter_enabled,
        ),
    )


async def callback_filter_min_rr(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать выбор min R:R."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    # Получаем настройки через SettingsService
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )

    if not settings_response.success or not settings_response.settings:
        return

    current = settings_response.settings.min_rr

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

    # Обновляем настройки через SettingsService
    settings_service = SettingsService()
    update_response = await settings_service.update_settings(
        UpdateSettingsRequest(user_id=update.effective_user.id, min_rr=value)
    )

    if not update_response.success or not update_response.settings:
        await query.answer("❌ Ошибка при обновлении настроек", show_alert=True)
        return

    settings = update_response.settings

    await query.edit_message_text(
        format_setting_updated("Min R:R", f"{value:.1f}"),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_filters_keyboard(
            settings.confidence_threshold,
            settings.min_rr,
            settings.regime_filter_enabled,
        ),
    )


async def callback_regime_toggle(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Переключить regime filter."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    # Получаем текущие настройки
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )

    if not settings_response.success or not settings_response.settings:
        return

    # Переключаем regime_filter_enabled
    new_value = not settings_response.settings.regime_filter_enabled

    # Обновляем настройки через SettingsService
    update_response = await settings_service.update_settings(
        UpdateSettingsRequest(user_id=update.effective_user.id, regime_filter_enabled=new_value)
    )

    if not update_response.success or not update_response.settings:
        await query.answer("❌ Ошибка при обновлении настроек", show_alert=True)
        return

    settings = update_response.settings

    await query.edit_message_text(
        "🎚 *Фильтры сигналов:*",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_filters_keyboard(
            settings.confidence_threshold,
            settings.min_rr,
            settings.regime_filter_enabled,
        ),
    )


async def callback_subscriptions(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать меню подписок."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    # Получаем настройки через SettingsService
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )

    if not settings_response.success or not settings_response.settings:
        return

    settings = settings_response.settings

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

    # Получаем текущие настройки через SettingsService
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )

    if not settings_response.success or not settings_response.settings:
        return

    new_value = not settings_response.settings.auto_subscribe

    # Обновляем auto_subscribe через SettingsService
    update_response = await settings_service.update_settings(
        UpdateSettingsRequest(user_id=update.effective_user.id, auto_subscribe=new_value)
    )

    if not update_response.success:
        await query.answer("❌ Ошибка при обновлении настроек", show_alert=True)
        return

    top_n = update_response.settings.top_n if update_response.settings else 20

    await query.edit_message_text(
        "📋 *Подписки*\n\n"
        "Управляйте инструментами, на которые приходят push-уведомления.",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_subscriptions_keyboard(
            new_value,
            top_n,
        ),
    )


async def callback_sub_top_n(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать выбор Top N."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    # Получаем настройки через SettingsService
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )

    if not settings_response.success or not settings_response.settings:
        return

    current = settings_response.settings.top_n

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

    # Обновляем настройки через SettingsService
    settings_service = SettingsService()
    update_response = await settings_service.update_settings(
        UpdateSettingsRequest(user_id=update.effective_user.id, top_n=value)
    )

    if not update_response.success or not update_response.settings:
        await query.answer("❌ Ошибка при обновлении настроек", show_alert=True)
        return

    settings = update_response.settings

    await query.edit_message_text(
        format_setting_updated("Top N", str(value)),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_subscriptions_keyboard(
            settings.auto_subscribe,
            settings.top_n,
        ),
    )


async def callback_sub_watchlist(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать watchlist (подписки)."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    # Получаем подписки через SubscriptionService
    subscription_service = SubscriptionService()
    subscriptions_response = await subscription_service.get_subscriptions(
        GetSubscriptionsRequest(user_id=update.effective_user.id)
    )

    if not subscriptions_response.success:
        await query.answer("❌ Ошибка при получении подписок", show_alert=True)
        return

    # Фильтруем активные подписки
    symbols = [sub.symbol for sub in subscriptions_response.subscriptions if sub.is_active]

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

    # Используем SubscriptionService для добавления подписки
    subscription_service = SubscriptionService()
    
    # Получаем настройки для определения таймфрейма по умолчанию
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )
    
    # Используем первый таймфрейм из настроек или "1h" по умолчанию
    timeframe = settings_response.settings.timeframes[0] if settings_response.success and settings_response.settings and settings_response.settings.timeframes else "1h"
    
    add_response = await subscription_service.add_subscription(
        AddSubscriptionRequest(
            user_id=update.effective_user.id,
            symbol=symbol,
            timeframe=timeframe,
        )
    )

    context.user_data["state"] = None

    if add_response.success and add_response.subscription:
        await update.message.reply_text(
            format_subscription_added(symbol),
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=get_back_to_menu_keyboard(),
        )
    else:
        await update.message.reply_text(
            f"❌ Не удалось добавить символ: {add_response.error or 'Неизвестная ошибка'}",
            reply_markup=get_back_to_menu_keyboard(),
        )


async def callback_remove_symbol(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Удалить символ из подписок."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    await query.answer()

    symbol = query.data.replace(CallbackData.REMOVE_PREFIX, "")

    # Используем SubscriptionService для удаления подписки
    subscription_service = SubscriptionService()
    
    # Получаем настройки для определения таймфрейма (нужен для RemoveSubscriptionRequest)
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )
    timeframe = settings_response.settings.timeframes[0] if settings_response.success and settings_response.settings and settings_response.settings.timeframes else "1h"
    
    remove_response = await subscription_service.remove_subscription(
        RemoveSubscriptionRequest(
            user_id=update.effective_user.id,
            symbol=symbol,
            timeframe=timeframe,
        )
    )

    if not remove_response.success:
        await query.answer(f"❌ Ошибка: {remove_response.error}", show_alert=True)
        return

    # Получаем обновленный список подписок
    subscriptions_response = await subscription_service.get_subscriptions(
        GetSubscriptionsRequest(user_id=update.effective_user.id)
    )
    
    symbols = [sub.symbol for sub in subscriptions_response.subscriptions if sub.is_active] if subscriptions_response.success else []

    page = context.user_data.get("watchlist_page", 0)

    await query.edit_message_text(
        format_subscription_removed(symbol),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_watchlist_keyboard(symbols, page=page),
    )


async def callback_page(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Пагинация watchlist (подписок)."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    await query.answer()

    page = int(query.data.replace(CallbackData.PAGE_PREFIX, ""))
    context.user_data["watchlist_page"] = page

    # Получаем подписки через SubscriptionService
    subscription_service = SubscriptionService()
    subscriptions_response = await subscription_service.get_subscriptions(
        GetSubscriptionsRequest(user_id=update.effective_user.id)
    )
    
    symbols = [sub.symbol for sub in subscriptions_response.subscriptions if sub.is_active] if subscriptions_response.success else []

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

    # Получаем настройки через SettingsService
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )
    
    if not settings_response.success or not settings_response.settings:
        return

    settings_dto = settings_response.settings

    # Проверяем subscription level для доступа к рынкам
    profile_service = ProfileService()
    profile_response = await profile_service.get_profile(
        GetProfileRequest(user_id=update.effective_user.id)
    )
    subscription_level_str = (
        profile_response.profile.subscription_level 
        if profile_response.success and profile_response.profile 
        else "free"
    )
    subscription_level = SubscriptionLevel(subscription_level_str)
    
    # Проверяем доступ к рынку
    if not SubscriptionLevelService.is_market_allowed(subscription_level, settings_dto.market_type):
        market_names = {
            MarketType.SPOT: "спот",
            MarketType.USDT_M: "фьючерсы USDT-M",
            MarketType.PERPETUAL: "перпетуальные контракты",
            MarketType.COIN_M: "фьючерсы COIN-M",
        }
        await query.edit_message_text(
            f"❌ Доступ к рынку {market_names.get(settings_dto.market_type, settings_dto.market_type.value)} "
            f"требует подписки PREMIUM или PRO.\n\n"
            f"Текущий уровень: {subscription_level.value.upper()}",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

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
    from decimal import Decimal

    try:
        service = ManualScanService()

        # Добавляем таймаут для сканирования (5 минут максимум)
        summary = await asyncio.wait_for(
            service.scan_market(
                exchange=settings_dto.exchange,
                market_type=settings_dto.market_type,
                mode=settings_dto.selection_mode,
                timeframes=settings_dto.timeframes,
                top_n=settings_dto.top_n,
                confidence_threshold=settings_dto.confidence_threshold,
                min_rr=settings_dto.min_rr,
                regime_filter_enabled=settings_dto.regime_filter_enabled,
                progress_callback=progress_callback,
            ),
            timeout=300.0,  # 5 минут
        )

        # Останавливаем обновления прогресса
        scan_completed[0] = True
        
        # Даём время завершиться pending progress tasks
        await asyncio.sleep(0.2)
        
        # Сохраняем сигналы через SignalService
        if summary.signals:
            signal_service = SignalService()
            
            for candidate in summary.signals:
                try:
                    # Преобразуем FeaturesSnapshot в dict если есть
                    features_dict = None
                    if candidate.features_snapshot:
                        features_dict = candidate.features_snapshot.to_dict()
                    
                    # Сохраняем сигнал через сервис
                    await signal_service.save_signal(
                        SaveSignalRequest(
                            exchange=candidate.exchange,
                            market_type=candidate.market_type,
                            symbol=candidate.symbol,
                            timeframe=candidate.timeframe,
                            direction=candidate.direction,
                            entry_price=Decimal(str(candidate.entry_price)),
                            entry_zone_low=Decimal(str(candidate.entry_zone_low)),
                            entry_zone_high=Decimal(str(candidate.entry_zone_high)),
                            stop_loss=Decimal(str(candidate.stop_loss)),
                            tp1=Decimal(str(candidate.tp1)),
                            tp2=Decimal(str(candidate.tp2)),
                            tp3=Decimal(str(candidate.tp3)),
                            risk_reward=candidate.risk_reward,
                            confidence=candidate.confidence,
                            regime_trend=candidate.regime.trend,
                            regime_volatility=candidate.regime.volatility,
                            reason=candidate.reason,
                            model_version=candidate.model_version,
                            features_snapshot=features_dict,
                        )
                    )
                except Exception as e:
                    logger.error(f"Failed to save signal {candidate.symbol} {candidate.timeframe} to DB: {e}")
        
        # Сохраняем summary в context для других кнопок
        context.user_data["last_scan_summary"] = summary
        context.user_data["last_scan_signals"] = summary.signals

        # Получаем уровень интерфейса пользователя для определения формата
        profile_service = ProfileService()
        user_level = await profile_service.get_interface_level(update.effective_user.id)
        show_confidence = user_level != "beginner"  # Новичкам не показываем confidence

        # Форматируем результат
        if not summary.signals:
            # Нет сигналов — показываем причины и быстрые действия
            result_text = format_scan_results_v2(summary, show_confidence=show_confidence)
            result_text += "\n" + format_scan_debug_explain(summary, settings_dto.confidence_threshold)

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

    # Получаем настройки через SettingsService
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )
    
    if not settings_response.success or not settings_response.settings:
        return

    settings_dto = settings_response.settings

    # Получаем сигналы через SignalService
    signal_service = SignalService()
    signals_response = await signal_service.get_signals_history(
        GetSignalsHistoryRequest(
            tg_user_id=update.effective_user.id,
            exchange=settings_dto.exchange,
            market_type=settings_dto.market_type,
            limit=10,
        )
    )

    if not signals_response.success or not signals_response.signals:
        await query.edit_message_text(
            "📊 *Последние сигналы*\n\nСигналов пока нет.",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=get_back_to_menu_keyboard(),
        )
        return


    # Получаем уровень интерфейса пользователя
    profile_service = ProfileService()
    user_level = await profile_service.get_interface_level(update.effective_user.id)
    show_confidence = user_level != "beginner"  # Новичкам не показываем confidence

    text = "📊 *Последние сигналы*\n\n"
    for sig in signals_response.signals:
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

    # Получаем настройки через SettingsService
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )
    
    if not settings_response.success or not settings_response.settings:
        return

    settings_dto = settings_response.settings

    # Получаем сигналы за последние 7 дней через SignalService
    week_ago = datetime.now(UTC) - timedelta(days=7)
    # Убираем timezone для PostgreSQL TIMESTAMP WITHOUT TIME ZONE
    week_ago = week_ago.replace(tzinfo=None)
    
    signal_service = SignalService()
    
    # Сначала пытаемся получить сигналы с фильтрами по настройкам пользователя
    signals_response = await signal_service.get_signals_history(
        GetSignalsHistoryRequest(
            tg_user_id=update.effective_user.id,
            exchange=settings_dto.exchange,
            market_type=settings_dto.market_type,
            start=week_ago,
            limit=1000,
        )
    )
    
    signals = signals_response.signals if signals_response.success else []
    
    # Если нет сигналов с настройками пользователя, показываем все сигналы
    if not signals:
        all_signals_response = await signal_service.get_signals_history(
            GetSignalsHistoryRequest(
                tg_user_id=update.effective_user.id,
                start=week_ago,
                limit=1000,
            )
        )
        signals = all_signals_response.signals if all_signals_response.success else []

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


async def callback_dashboard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Показать dashboard — состояние рынка.
    
    Level Up: новый экран с режимом/whale/meta.
    """
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()
    
    # Получаем настройки пользователя
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )
    
    if not settings_response.success or not settings_response.settings:
        await query.edit_message_text(
            "❌ Ошибка при получении настроек. Выполните /start",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=get_back_to_menu_keyboard(),
        )
        return
    
    settings_dto = settings_response.settings
    
    # Показываем loading
    await query.edit_message_text(
        "📊 *Загрузка dashboard...*\n\nПолучаем данные рынка...",
        parse_mode=ParseMode.MARKDOWN,
    )
    
    try:
        from src.data.collectors import get_collector
        from src.strategy.ml_engine import FeatureBuilder
        from src.level_up.dashboard import DashboardBuilder, render_config_for_level, DashboardRenderer
        from src.app.services.profile import ProfileService
        
        # Получаем уровень интерфейса
        profile_service = ProfileService()
        profile_response = await profile_service.get_profile(
            GetProfileRequest(user_id=update.effective_user.id)
        )
        user_level = (
            profile_response.profile.interface_level 
            if profile_response.success and profile_response.profile 
            else "beginner"
        )
        
        # Выбираем первый таймфрейм из настроек
        timeframe = settings_dto.active_timeframes[0] if settings_dto.active_timeframes else "1h"
        # Выбираем символ (BTC как базовый для overview)
        symbol = "BTC/USDT"
        
        collector = get_collector(settings_dto.exchange)
        feature_builder = FeatureBuilder()
        dashboard_builder = DashboardBuilder()
        
        dashboard = await dashboard_builder.build_for_symbol(
            symbol=symbol,
            timeframe=timeframe,
            exchange=settings_dto.exchange.value,
            market_type=settings_dto.market_type.value,
            collector=collector,
            feature_builder=feature_builder,
        )
        
        if dashboard is None:
            await query.edit_message_text(
                "❌ Не удалось получить данные рынка. Попробуйте позже.",
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=get_back_to_menu_keyboard(),
            )
            return
        
        # Рендерим для уровня пользователя
        render_config = render_config_for_level(user_level)
        renderer = DashboardRenderer(render_config)
        dashboard_text = renderer.render(dashboard)
        
        await query.edit_message_text(
            dashboard_text,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=get_back_to_menu_keyboard(),
        )
    
    except Exception as e:
        logger.error(f"Dashboard error: {e}", exc_info=True)
        await query.edit_message_text(
            f"❌ Ошибка при получении dashboard: {e}",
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

    # Получаем уровень интерфейса пользователя через ProfileService
    profile_service = ProfileService()
    user_level = await profile_service.get_interface_level(update.effective_user.id)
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
        
        # Получаем user_id через ProfileService
        profile_service = ProfileService()
        profile_response = await profile_service.get_profile(
            GetProfileRequest(user_id=update.effective_user.id)
        )
        
        if not profile_response.success or not profile_response.profile:
            await query.edit_message_text(
                "❌ Пользователь не найден.",
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=get_back_to_menu_keyboard(),
            )
            return
        
        renderer = await UserContextAdapter.get_renderer_for_user(profile_response.profile.user_id)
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


async def callback_signal_disable_symbol(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Отключить уведомления для символа (mute)."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    await query.answer()

    symbol = query.data.replace(CallbackData.SIGNAL_DISABLE_SYMBOL, "")

    # Отключаем через SignalService
    signal_service = SignalService()
    await signal_service.disable_symbol_subscription(update.effective_user.id, symbol)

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

    # Записываем действие через SignalService
    signal_service = SignalService()
    response = await signal_service.record_signal_action(
        RecordSignalActionRequest(
            tg_user_id=update.effective_user.id,
            signal_id=signal_id,
            action="FOLLOW",
        )
    )
    
    if not response.success:
        await query.edit_message_text("❌ Пользователь не найден")
        return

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

    # Записываем действие через SignalService
    signal_service = SignalService()
    response = await signal_service.record_signal_action(
        RecordSignalActionRequest(
            tg_user_id=update.effective_user.id,
            signal_id=signal_id,
            action="IGNORE",
        )
    )
    
    if not response.success:
        await query.edit_message_text("❌ Пользователь не найден")
        return

    await query.answer("❌ Сигнал пропущен")


async def callback_signal_disable_tf(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Убрать таймфрейм из настроек пользователя."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    await query.answer()

    tf_to_remove = query.data.replace(CallbackData.SIGNAL_DISABLE_TF, "")

    # Получаем текущие настройки через SettingsService
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )
    
    if not settings_response.success or not settings_response.settings:
        await query.edit_message_text(
            "❌ Пользователь не найден.",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=get_back_to_menu_keyboard(),
        )
        return

    current_tfs = list(settings_response.settings.timeframes)
    if tf_to_remove in current_tfs:
        current_tfs.remove(tf_to_remove)
        if current_tfs:
            # Обновляем через SettingsService
            await settings_service.update_settings(
                UpdateSettingsRequest(user_id=update.effective_user.id, timeframes=current_tfs)
            )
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

    # Получаем текущие настройки через SettingsService
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )
    
    if not settings_response.success or not settings_response.settings:
        return

    current = settings_response.settings.confidence_threshold
    new_value = max(0.45, current - 0.05)  # Минимум 45%

    # Обновляем через SettingsService
    await settings_service.update_settings(
        UpdateSettingsRequest(user_id=update.effective_user.id, confidence_threshold=new_value)
    )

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

    # Получаем текущие настройки через SettingsService
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )
    
    if not settings_response.success or not settings_response.settings:
        return

    current = settings_response.settings.min_rr
    new_value = max(1.0, current - 0.5)  # Минимум 1.0

    # Обновляем через SettingsService
    await settings_service.update_settings(
        UpdateSettingsRequest(user_id=update.effective_user.id, min_rr=new_value)
    )

    await query.edit_message_text(
        f"✅ Порог Min R:R понижен: `{current:.1f}` → `{new_value:.1f}`\n\n"
        f"Теперь попробуйте снова запустить сканирование.",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_main_menu_keyboard(),
    )


# ==================== Watchlist и Analysis Mode handlers ====================


async def callback_analysis_mode_select(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик выбора режима анализа."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    await query.answer()

    mode_str = query.data.replace(CallbackData.ANALYSIS_MODE_PREFIX, "")
    mode_map = {
        "market_scan": "market_scan",
        "watchlist": "watchlist",
        "both": "both",
    }
    analysis_mode = mode_map.get(mode_str, "market_scan")

    # Обновляем профиль через ProfileService
    profile_service = ProfileService()
    update_response = await profile_service.update_profile(
        UpdateProfileRequest(
            user_id=update.effective_user.id,
            analysis_mode=analysis_mode,
        )
    )
    
    if not update_response.success:
        await query.edit_message_text("❌ Пользователь не найден")
        return

    mode_names = {
        "market_scan": "📊 Весь рынок",
        "watchlist": "⭐ Выбранные пары",
        "both": "🔄 Оба режима",
    }
    mode_name = mode_names.get(analysis_mode, analysis_mode)

    await query.edit_message_text(
        f"✅ Режим анализа изменён на: *{mode_name}*",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_analysis_mode_keyboard(),
    )


async def callback_watchlist_add(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Запросить ввод символа для добавления в watchlist."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    context.user_data["state"] = States.WAITING_WATCHLIST_SYMBOL

    await query.edit_message_text(
        "➕ *Добавить пару в watchlist*\n\n"
        "Введите символ в формате `ETH`, `ETHUSDT` или `ETH/USDT`:",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_back_to_menu_keyboard(),
    )


async def handle_watchlist_symbol_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработать ввод символа для watchlist."""
    if not update.message or not update.effective_user:
        return

    if context.user_data.get("state") != States.WAITING_WATCHLIST_SYMBOL:
        return

    symbol = update.message.text.strip().upper()
    # Нормализуем формат
    if "/" not in symbol:
        for quote in ["USDT", "BTC", "ETH", "BUSD"]:
            if symbol.endswith(quote):
                symbol = f"{symbol[:-len(quote)]}/{quote}"
                break
        else:
            # Если не нашли quote, добавляем /USDT по умолчанию
            symbol = f"{symbol}/USDT"

    # Получаем профиль пользователя для проверки лимитов
    user_service = UserService()
    profile_response = await user_service.get_user_profile(
        GetUserProfileRequest(user_id=update.effective_user.id)
    )
    
    if not profile_response.success:
        await update.message.reply_text("❌ Ошибка при получении профиля")
        context.user_data["state"] = None
        return

    # Получаем watchlist для проверки лимитов
    watchlist_service = WatchlistService()
    watchlist_response = await watchlist_service.get_watchlist(
        GetWatchlistRequest(user_id=update.effective_user.id)
    )
    
    if not watchlist_response.success:
        await update.message.reply_text("❌ Ошибка при получении watchlist")
        context.user_data["state"] = None
        return

    # Лимиты по уровню интерфейса
    limits = {
        "beginner": 1,
        "advanced": 3,
        "pro": 999,  # Без ограничений
    }
    limit = limits.get(profile_response.interface_level, 1)
    
    current_symbols = watchlist_response.watchlist.symbols if watchlist_response.watchlist else []
    
    if len(current_symbols) >= limit:
        level_names = {
            "beginner": "новичок",
            "advanced": "продвинутый",
            "pro": "профессионал",
        }
        level_name = level_names.get(profile_response.interface_level, "новичок")
        next_level = "продвинутый" if profile_response.interface_level == "beginner" else "профессионал"
        
        await update.message.reply_text(
            f"❌ *Лимит достигнут*\n\n"
            f"На уровне *{level_name}* можно отслеживать до {limit} пар.\n"
            f"Переключитесь на уровень *{next_level}* (`/mode`) для увеличения лимита.",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=get_back_to_menu_keyboard(),
        )
        context.user_data["state"] = None
        return

    # Проверяем доступность символа на бирже
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=update.effective_user.id)
    )
    
    if not settings_response.success or not settings_response.settings:
        await update.message.reply_text("❌ Ошибка при получении настроек")
        context.user_data["state"] = None
        return

    from src.data.collectors import get_collector
    collector = get_collector(settings_response.settings.exchange)
    markets = await collector.fetch_markets(settings_response.settings.market_type)
    available_symbols = [m["symbol"] for m in markets]
    
    if symbol not in available_symbols:
        await update.message.reply_text(
            f"❌ *Пара не найдена*\n\n"
            f"Пара `{symbol}` не найдена на бирже {settings_response.settings.exchange.value}.\n"
            f"Проверьте правильность написания.",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=get_back_to_menu_keyboard(),
        )
        context.user_data["state"] = None
        return

    # Добавляем символ через WatchlistService
    add_response = await watchlist_service.add_symbol(
        AddWatchlistSymbolRequest(
            user_id=update.effective_user.id,
            symbol=symbol,
        )
    )

    context.user_data["state"] = None

    if add_response.success:
        await update.message.reply_text(
            f"✅ `{symbol}` добавлен в отслеживание",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=get_back_to_menu_keyboard(),
        )
    else:
        error_msg = add_response.error or "Неизвестная ошибка"
        if "already in watchlist" in error_msg.lower():
            await update.message.reply_text(
                f"⚠️ `{symbol}` уже есть в watchlist",
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=get_back_to_menu_keyboard(),
            )
        else:
            await update.message.reply_text(
                f"❌ Ошибка: {error_msg}",
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=get_back_to_menu_keyboard(),
            )


async def callback_watchlist_remove(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Удалить символ из watchlist."""
    query = update.callback_query
    if not query or not query.data or not update.effective_user:
        return

    await query.answer()

    symbol = query.data.replace(CallbackData.WATCHLIST_REMOVE, "")

    # Используем WatchlistService для удаления символа
    watchlist_service = WatchlistService()
    remove_response = await watchlist_service.remove_symbol(
        RemoveWatchlistSymbolRequest(
            user_id=update.effective_user.id,
            symbol=symbol,
        )
    )

    if not remove_response.success:
        await query.answer(f"❌ Ошибка: {remove_response.error}", show_alert=True)
        return

    # Получаем обновленный watchlist для отображения статуса
    watchlist_response = await watchlist_service.get_watchlist(
        GetWatchlistRequest(user_id=update.effective_user.id)
    )
    
    is_active = watchlist_response.watchlist.is_active if watchlist_response.success and watchlist_response.watchlist else True

    await query.edit_message_text(
        f"✅ `{symbol}` удалён из watchlist",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_watchlist_management_keyboard(is_active),
    )


async def callback_watchlist_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать список символов в watchlist."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    # Получаем watchlist через WatchlistService
    watchlist_service = WatchlistService()
    watchlist_response = await watchlist_service.get_watchlist(
        GetWatchlistRequest(user_id=update.effective_user.id)
    )

    if not watchlist_response.success:
        await query.edit_message_text("❌ Ошибка при получении watchlist")
        return

    symbols = watchlist_response.watchlist.symbols if watchlist_response.watchlist else []
    context.user_data["watchlist_page"] = 0

    if not symbols:
        text = "📝 *Watchlist пуст*\n\nДобавьте символы для отслеживания."
    else:
        text = f"📝 *Watchlist* ({len(symbols)} символов)\n\nНажмите на символ для удаления."

    await query.edit_message_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_watchlist_symbols_keyboard(symbols, page=0),
    )


async def callback_watchlist_toggle(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Включить/выключить отслеживание watchlist."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    # Получаем текущий статус watchlist
    watchlist_service = WatchlistService()
    watchlist_response = await watchlist_service.get_watchlist(
        GetWatchlistRequest(user_id=update.effective_user.id)
    )

    if not watchlist_response.success:
        await query.edit_message_text("❌ Ошибка при получении watchlist")
        return

    # Переключаем статус
    current_status = watchlist_response.watchlist.is_active if watchlist_response.watchlist else True
    new_status = not current_status

    # Обновляем через WatchlistService
    set_activity_response = await watchlist_service.set_activity(
        SetWatchlistActivityRequest(
            user_id=update.effective_user.id,
            is_active=new_status,
        )
    )

    if not set_activity_response.success:
        await query.answer(f"❌ Ошибка: {set_activity_response.error}", show_alert=True)
        return

    status_text = "🟢 Включено" if new_status else "🔴 Выключено"
    await query.edit_message_text(
        f"✅ Отслеживание watchlist: {status_text}",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_watchlist_management_keyboard(new_status),
    )


async def callback_watchlist_timeframes(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Настроить таймфреймы для watchlist."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    # Пока используем таймфреймы из user_settings
    # В будущем можно добавить отдельную настройку
    await query.edit_message_text(
        "⚙️ *Настройка таймфреймов*\n\n"
        "В данный момент watchlist использует таймфреймы из основных настроек.\n"
        "Используйте `/settings` для изменения таймфреймов.",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_watchlist_management_keyboard(True),
    )


async def callback_watchlist_back(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Вернуться к управлению watchlist."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()

    await cmd_watchlist(update, context)


# ============ LEVEL UP: ACCEPTANCE FLOW ============


async def callback_accept_terms(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик принятия условий использования."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()
    
    user_id = update.effective_user.id
    logger.info(f"User {user_id} accepted terms")
    
    # Записываем согласие
    acceptance_flow = AcceptanceFlow()
    await acceptance_flow.record_acceptance(user_id, accepted=True)
    
    # Сохраняем в context для предотвращения повторного показа
    context.user_data["terms_accepted"] = True
    
    # После acceptance - показываем welcome для выбора уровня
    welcome_text = format_welcome()
    
    await query.edit_message_text(
        welcome_text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_level_selection_keyboard(),
    )


async def callback_decline_terms(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик отказа от условий использования."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()
    
    user_id = update.effective_user.id
    logger.info(f"User {user_id} declined terms")
    
    # Записываем отказ
    acceptance_flow = AcceptanceFlow()
    await acceptance_flow.record_acceptance(user_id, accepted=False)
    
    # Показываем сообщение об отказе
    decline_msg = AcceptanceFlow.get_decline_message()
    
    await query.edit_message_text(
        decline_msg,
        parse_mode=ParseMode.MARKDOWN,
    )


def add_disclaimer_to_signal(text: str, is_futures: bool = False) -> str:
    """
    Добавить дисклеймер к тексту сигнала.
    
    Args:
        text: исходный текст сигнала
        is_futures: True для фьючерсных сигналов
        
    Returns:
        Текст с дисклеймером
    """
    disclaimer = Disclaimers.get_signal_disclaimer(is_futures=is_futures)
    return f"{text}\n\n{disclaimer}"


# ============ LEVEL UP: LEVEL SELECTION ============


async def callback_level_beginner(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик выбора уровня 'Новичок'."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()
    
    user_id = update.effective_user.id
    
    # Устанавливаем уровень интерфейса
    from src.app.services.user import UserService
    user_service = UserService()
    
    # TODO: Обновить interface_level через ProfileService
    # Пока сохраняем в context
    context.user_data["interface_level"] = "beginner"
    context.user_data["onboarding_completed"] = False
    
    # Показываем экран начала onboarding
    onboarding_text = (
        "🟢 Вы выбрали режим *НОВИЧКА*\n\n"
        "*Важно:*\n"
        "NAUM НЕ торгует за вас.\n"
        "NAUM помогает вам НЕ ТЕРЯТЬ деньги.\n\n"
        "Перед началом — короткое обучение."
    )
    
    await query.edit_message_text(
        onboarding_text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_onboarding_start_keyboard(),
    )


async def callback_level_advanced(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик выбора уровня 'Продвинутый'."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()
    
    user_id = update.effective_user.id
    
    # Устанавливаем уровень интерфейса через ProfileService
    from src.app.services.profile import ProfileService
    from src.app.services.profile.profile_service import UpdateProfileRequest
    from datetime import UTC, datetime
    
    profile_service = ProfileService()
    await profile_service.update_profile(UpdateProfileRequest(
        user_id=user_id,
        interface_level="advanced",
        onboarding_completed_at=datetime.now(UTC),  # Продвинутые пропускают onboarding, но помечаем как completed
    ))
    
    # Показываем главное меню
    await _show_main_menu_after_level_selection(query, user_id, "advanced")


async def callback_level_pro(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик выбора уровня 'Профессионал'."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()
    
    user_id = update.effective_user.id
    
    # Устанавливаем уровень интерфейса через ProfileService
    from src.app.services.profile import ProfileService
    from src.app.services.profile.profile_service import UpdateProfileRequest
    from datetime import UTC, datetime
    
    profile_service = ProfileService()
    await profile_service.update_profile(UpdateProfileRequest(
        user_id=user_id,
        interface_level="pro",
        onboarding_completed_at=datetime.now(UTC),  # Профи пропускают onboarding, но помечаем как completed
    ))
    
    # Показываем главное меню
    await _show_main_menu_after_level_selection(query, user_id, "pro")


async def _show_main_menu_after_level_selection(query, user_id: int, interface_level: str) -> None:
    """Показать главное меню после выбора уровня."""
    settings_service = SettingsService()
    settings_response = await settings_service.get_settings(
        GetSettingsRequest(user_id=user_id)
    )
    
    if not settings_response.success or not settings_response.settings:
        await query.edit_message_text("❌ Ошибка при получении настроек.")
        return
    
    text = format_main_menu(settings_response.settings, interface_level=interface_level)
    
    await query.edit_message_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_main_menu_keyboard(),
    )


# ============ LEVEL UP: ONBOARDING FLOW ============


async def callback_onboarding_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик начала onboarding (шаг 1: Что делает NAUM)."""
    query = update.callback_query
    if not query:
        return

    await query.answer()
    
    # Инициализируем шаг onboarding
    context.user_data["onboarding_step"] = 1
    
    text = format_onboarding_what_does_naum()
    
    await query.edit_message_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=get_onboarding_next_keyboard(),
    )


async def callback_onboarding_next(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик следующего шага onboarding."""
    query = update.callback_query
    if not query:
        return

    await query.answer()
    
    step = context.user_data.get("onboarding_step", 1)
    step += 1
    context.user_data["onboarding_step"] = step
    
    if step == 2:
        # Шаг 2: Чего NAUM НЕ делает
        text = format_onboarding_what_naum_doesnt_do()
        keyboard = get_onboarding_next_keyboard()
    elif step == 3:
        # Шаг 3: Главная идея
        text = format_onboarding_main_idea()
        keyboard = get_onboarding_finish_keyboard()
    else:
        # Завершаем
        await callback_onboarding_finish(update, context)
        return
    
    await query.edit_message_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=keyboard,
    )


async def callback_onboarding_finish(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик завершения onboarding."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()
    
    user_id = update.effective_user.id
    
    # Сохраняем статус onboarding в БД
    from src.app.services.profile import ProfileService
    from src.app.services.profile.profile_service import UpdateProfileRequest
    from datetime import UTC, datetime
    
    profile_service = ProfileService()
    await profile_service.update_profile(UpdateProfileRequest(
        user_id=user_id,
        onboarding_completed_at=datetime.now(UTC),
    ))
    
    # Показываем главное меню
    await _show_main_menu_after_level_selection(query, user_id, "beginner")


async def callback_onboarding_skip(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик пропуска onboarding."""
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()
    
    user_id = update.effective_user.id
    
    # Сохраняем статус onboarding в БД (пропустили = считаем пройденным)
    from src.app.services.profile import ProfileService
    from src.app.services.profile.profile_service import UpdateProfileRequest
    from datetime import UTC, datetime
    
    profile_service = ProfileService()
    await profile_service.update_profile(UpdateProfileRequest(
        user_id=user_id,
        onboarding_completed_at=datetime.now(UTC),
    ))
    
    # Показываем главное меню
    await _show_main_menu_after_level_selection(query, user_id, "beginner")

