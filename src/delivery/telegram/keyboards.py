"""
Клавиатуры для Telegram бота.
"""
from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from src.config import Exchange, FrequencyProfile, MarketType, SelectionMode, TimeframeConfig


class CallbackData:
    """Константы callback_data для кнопок."""

    # Главное меню
    MENU = "menu"
    SCAN_NOW = "scan_now"
    DASHBOARD = "dashboard"  # Level Up: Dashboard
    SUBSCRIPTIONS = "subscriptions"
    SETTINGS = "settings"
    LAST_SIGNALS = "last_signals"
    STATS = "stats"
    HELP = "help"

    # Настройки
    SETTINGS_EXCHANGE = "settings:exchange"
    SETTINGS_MARKET = "settings:market"
    SETTINGS_MODE = "settings:mode"
    SETTINGS_TIMEFRAMES = "settings:timeframes"
    SETTINGS_FREQUENCY = "settings:frequency"
    SETTINGS_FILTERS = "settings:filters"
    SETTINGS_INTERFACE_LEVEL = "settings:interface_level"
    SETTINGS_BACK = "settings:back"

    # Биржи
    EXCHANGE_PREFIX = "exchange:"
    EXCHANGE_BINANCE = "exchange:binance"
    EXCHANGE_BYBIT = "exchange:bybit"
    EXCHANGE_OKX = "exchange:okx"

    # Рынки
    MARKET_PREFIX = "market:"
    MARKET_SPOT = "market:spot"
    MARKET_USDT_M = "market:usdt_m"
    MARKET_COIN_M = "market:coin_m"

    # Режим отбора
    MODE_PREFIX = "mode:"
    MODE_LIQUIDITY = "mode:liquidity"
    MODE_VOLATILITY = "mode:volatility"
    MODE_AUTO = "mode:auto"

    # Таймфреймы
    TF_PREFIX = "tf:"
    TF_SAVE = "tf:save"

    # Частота
    FREQ_PREFIX = "freq:"
    FREQ_RARE = "freq:rare"
    FREQ_MODERATE = "freq:moderate"
    FREQ_FREQUENT = "freq:frequent"

    # Фильтры
    FILTER_CONFIDENCE = "filter:confidence"
    FILTER_MIN_RR = "filter:min_rr"
    FILTER_REGIME = "filter:regime"
    FILTER_BACK = "filter:back"

    # Confidence thresholds
    CONF_PREFIX = "conf:"

    # Min RR
    RR_PREFIX = "rr:"

    # Regime filter
    REGIME_TOGGLE = "regime:toggle"
    
    # Legal: Acceptance Flow
    ACCEPT_TERMS = "legal:accept"
    DECLINE_TERMS = "legal:decline"
    
    # Onboarding
    ONBOARDING_START = "onboarding:start"
    ONBOARDING_SKIP = "onboarding:skip"
    ONBOARDING_NEXT = "onboarding:next"
    ONBOARDING_FINISH = "onboarding:finish"
    
    # Level selection (для welcome)
    LEVEL_BEGINNER = "level:beginner"
    LEVEL_ADVANCED = "level:advanced"
    LEVEL_PRO = "level:pro"

    # Подписки
    SUB_AUTO_TOGGLE = "sub:auto"
    SUB_TOP_N = "sub:topn"
    SUB_WATCHLIST = "sub:watchlist"
    SUB_ADD = "sub:add"
    SUB_REMOVE = "sub:remove"
    SUB_BACK = "sub:back"

    # TopN
    TOPN_PREFIX = "topn:"

    # Удаление символа
    REMOVE_PREFIX = "remove:"

    # Пагинация
    PAGE_PREFIX = "page:"

    # Сигналы
    SIGNAL_DETAILS = "sig:details:"
    SIGNAL_DISABLE_SYMBOL = "sig:dis_sym:"
    SIGNAL_DISABLE_TF = "sig:dis_tf:"
    SIGNAL_FOLLOW = "sig:follow:"
    SIGNAL_IGNORE = "sig:ignore:"

    # Watchlist
    WATCHLIST_ADD = "watchlist:add"
    WATCHLIST_REMOVE = "watchlist:remove:"
    WATCHLIST_LIST = "watchlist:list"
    WATCHLIST_TOGGLE = "watchlist:toggle"
    WATCHLIST_TIMEFRAMES = "watchlist:timeframes"
    WATCHLIST_BACK = "watchlist:back"

    # Analysis mode
    ANALYSIS_MODE_PREFIX = "analysis_mode:"
    ANALYSIS_MODE_MARKET = "analysis_mode:market_scan"
    ANALYSIS_MODE_WATCHLIST = "analysis_mode:watchlist"
    ANALYSIS_MODE_BOTH = "analysis_mode:both"

    # Scan pair
    SCAN_PAIR = "scan_pair:"

    # Скан
    SCAN_MORE = "scan:more"
    SCAN_BY_TF = "scan:by_tf"

    # Уровень интерфейса
    MODE_LEVEL_PREFIX = "mode_level:"
    MODE_LEVEL_BEGINNER = "mode_level:beginner"
    MODE_LEVEL_ADVANCED = "mode_level:advanced"
    MODE_LEVEL_PRO = "mode_level:pro"

    # Быстрые действия (при 0 сигналов)
    QUICK_LOWER_CONF = "quick:lower_conf"
    QUICK_LOWER_RR = "quick:lower_rr"


def get_main_menu_keyboard() -> InlineKeyboardMarkup:
    """Главное меню."""
    keyboard = [
        [InlineKeyboardButton("🔍 Сканировать сейчас", callback_data=CallbackData.SCAN_NOW)],
        [InlineKeyboardButton("📊 Состояние рынка", callback_data=CallbackData.DASHBOARD)],
        [
            InlineKeyboardButton("📋 Подписки", callback_data=CallbackData.SUBSCRIPTIONS),
            InlineKeyboardButton("⚙️ Настройки", callback_data=CallbackData.SETTINGS),
        ],
        [
            InlineKeyboardButton("📈 Последние сигналы", callback_data=CallbackData.LAST_SIGNALS),
            InlineKeyboardButton("📉 Статистика", callback_data=CallbackData.STATS),
        ],
        [InlineKeyboardButton("❓ Помощь", callback_data=CallbackData.HELP)],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_acceptance_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура для acceptance flow (согласие с условиями)."""
    keyboard = [
        [InlineKeyboardButton("✅ Принимаю условия", callback_data=CallbackData.ACCEPT_TERMS)],
        [InlineKeyboardButton("❌ Не принимаю", callback_data=CallbackData.DECLINE_TERMS)],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_level_selection_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура для выбора уровня при первом запуске."""
    keyboard = [
        [InlineKeyboardButton("🟢 Я новичок", callback_data=CallbackData.LEVEL_BEGINNER)],
        [InlineKeyboardButton("🔵 Я торгую сам", callback_data=CallbackData.LEVEL_ADVANCED)],
        [InlineKeyboardButton("🔴 Я профессионал", callback_data=CallbackData.LEVEL_PRO)],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_onboarding_start_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура для начала onboarding."""
    keyboard = [
        [InlineKeyboardButton("▶️ Начать обучение", callback_data=CallbackData.ONBOARDING_START)],
        [InlineKeyboardButton("⏭ Пропустить (не рекомендуется)", callback_data=CallbackData.ONBOARDING_SKIP)],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_onboarding_next_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура для следующего шага onboarding."""
    keyboard = [
        [InlineKeyboardButton("Далее →", callback_data=CallbackData.ONBOARDING_NEXT)],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_onboarding_finish_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура для завершения onboarding."""
    keyboard = [
        [InlineKeyboardButton("Перейти в систему →", callback_data=CallbackData.ONBOARDING_FINISH)],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_settings_keyboard() -> InlineKeyboardMarkup:
    """Меню настроек."""
    keyboard = [
        [InlineKeyboardButton("🏦 Биржа", callback_data=CallbackData.SETTINGS_EXCHANGE)],
        [InlineKeyboardButton("📊 Рынок", callback_data=CallbackData.SETTINGS_MARKET)],
        [InlineKeyboardButton("🎯 Режим отбора", callback_data=CallbackData.SETTINGS_MODE)],
        [InlineKeyboardButton("⏱ Таймфреймы", callback_data=CallbackData.SETTINGS_TIMEFRAMES)],
        [InlineKeyboardButton("🔔 Частота сигналов", callback_data=CallbackData.SETTINGS_FREQUENCY)],
        [InlineKeyboardButton("🎚 Фильтры", callback_data=CallbackData.SETTINGS_FILTERS)],
        [InlineKeyboardButton("🎚 Уровень интерфейса", callback_data=CallbackData.SETTINGS_INTERFACE_LEVEL)],
        [InlineKeyboardButton("◀️ Назад", callback_data=CallbackData.MENU)],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_exchange_keyboard(current: Exchange) -> InlineKeyboardMarkup:
    """Выбор биржи."""
    def mark(ex: Exchange) -> str:
        return "✓ " if ex == current else ""

    keyboard = [
        [
            InlineKeyboardButton(
                f"{mark(Exchange.BINANCE)}Binance",
                callback_data=CallbackData.EXCHANGE_BINANCE,
            )
        ],
        [
            InlineKeyboardButton(
                f"{mark(Exchange.BYBIT)}Bybit",
                callback_data=CallbackData.EXCHANGE_BYBIT,
            )
        ],
        [
            InlineKeyboardButton(
                f"{mark(Exchange.OKX)}OKX",
                callback_data=CallbackData.EXCHANGE_OKX,
            )
        ],
        [InlineKeyboardButton("◀️ Назад", callback_data=CallbackData.SETTINGS_BACK)],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_market_keyboard(current: MarketType) -> InlineKeyboardMarkup:
    """Выбор типа рынка."""
    def mark(mt: MarketType) -> str:
        return "✓ " if mt == current else ""

    keyboard = [
        [
            InlineKeyboardButton(
                f"{mark(MarketType.SPOT)}Spot",
                callback_data=CallbackData.MARKET_SPOT,
            )
        ],
        [
            InlineKeyboardButton(
                f"{mark(MarketType.USDT_M)}Futures USDT-M",
                callback_data=CallbackData.MARKET_USDT_M,
            )
        ],
        [
            InlineKeyboardButton(
                f"{mark(MarketType.COIN_M)}Futures Coin-M",
                callback_data=CallbackData.MARKET_COIN_M,
            )
        ],
        [InlineKeyboardButton("◀️ Назад", callback_data=CallbackData.SETTINGS_BACK)],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_mode_keyboard(current: SelectionMode) -> InlineKeyboardMarkup:
    """Выбор режима отбора инструментов."""
    def mark(m: SelectionMode) -> str:
        return "✓ " if m == current else ""

    keyboard = [
        [
            InlineKeyboardButton(
                f"{mark(SelectionMode.LIQUIDITY)}Liquidity",
                callback_data=CallbackData.MODE_LIQUIDITY,
            )
        ],
        [
            InlineKeyboardButton(
                f"{mark(SelectionMode.VOLATILITY)}Volatility",
                callback_data=CallbackData.MODE_VOLATILITY,
            )
        ],
        [
            InlineKeyboardButton(
                f"{mark(SelectionMode.AUTO)}Auto",
                callback_data=CallbackData.MODE_AUTO,
            )
        ],
        [InlineKeyboardButton("◀️ Назад", callback_data=CallbackData.SETTINGS_BACK)],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_timeframes_keyboard(selected: list[str]) -> InlineKeyboardMarkup:
    """Мультивыбор таймфреймов."""
    all_tfs = TimeframeConfig.ALL_TIMEFRAMES
    buttons = []

    # По 3 в ряд
    row = []
    for tf in all_tfs:
        mark = "✓ " if tf in selected else ""
        row.append(
            InlineKeyboardButton(f"{mark}{tf}", callback_data=f"{CallbackData.TF_PREFIX}{tf}")
        )
        if len(row) == 3:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)

    buttons.append([InlineKeyboardButton("💾 Сохранить", callback_data=CallbackData.TF_SAVE)])
    buttons.append([InlineKeyboardButton("◀️ Назад", callback_data=CallbackData.SETTINGS_BACK)])

    return InlineKeyboardMarkup(buttons)


def get_frequency_keyboard(current: FrequencyProfile) -> InlineKeyboardMarkup:
    """Выбор частоты сигналов."""
    def mark(f: FrequencyProfile) -> str:
        return "✓ " if f == current else ""

    keyboard = [
        [
            InlineKeyboardButton(
                f"{mark(FrequencyProfile.RARE)}Редко",
                callback_data=CallbackData.FREQ_RARE,
            )
        ],
        [
            InlineKeyboardButton(
                f"{mark(FrequencyProfile.MODERATE)}Умеренно",
                callback_data=CallbackData.FREQ_MODERATE,
            )
        ],
        [
            InlineKeyboardButton(
                f"{mark(FrequencyProfile.FREQUENT)}Часто",
                callback_data=CallbackData.FREQ_FREQUENT,
            )
        ],
        [InlineKeyboardButton("◀️ Назад", callback_data=CallbackData.SETTINGS_BACK)],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_filters_keyboard(
    confidence_threshold: float,
    min_rr: float,
    regime_filter_enabled: bool,
) -> InlineKeyboardMarkup:
    """Меню фильтров."""
    regime_status = "✓ ON" if regime_filter_enabled else "✗ OFF"

    keyboard = [
        [
            InlineKeyboardButton(
                f"Confidence: {confidence_threshold:.0%}",
                callback_data=CallbackData.FILTER_CONFIDENCE,
            )
        ],
        [
            InlineKeyboardButton(
                f"Min R:R: {min_rr:.1f}",
                callback_data=CallbackData.FILTER_MIN_RR,
            )
        ],
        [
            InlineKeyboardButton(
                f"Regime filter: {regime_status}",
                callback_data=CallbackData.REGIME_TOGGLE,
            )
        ],
        [InlineKeyboardButton("◀️ Назад", callback_data=CallbackData.SETTINGS_BACK)],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_confidence_keyboard(current: float) -> InlineKeyboardMarkup:
    """Выбор порога confidence."""
    thresholds = [0.55, 0.60, 0.65, 0.70]
    keyboard = []

    for thresh in thresholds:
        mark = "✓ " if abs(current - thresh) < 0.01 else ""
        keyboard.append([
            InlineKeyboardButton(
                f"{mark}{thresh:.0%}",
                callback_data=f"{CallbackData.CONF_PREFIX}{thresh}",
            )
        ])

    keyboard.append([InlineKeyboardButton("◀️ Назад", callback_data=CallbackData.FILTER_BACK)])
    return InlineKeyboardMarkup(keyboard)


def get_min_rr_keyboard(current: float) -> InlineKeyboardMarkup:
    """Выбор минимального R:R."""
    values = [1.5, 2.0, 2.5, 3.0]
    keyboard = []

    for val in values:
        mark = "✓ " if abs(current - val) < 0.01 else ""
        keyboard.append([
            InlineKeyboardButton(
                f"{mark}{val:.1f}",
                callback_data=f"{CallbackData.RR_PREFIX}{val}",
            )
        ])

    keyboard.append([InlineKeyboardButton("◀️ Назад", callback_data=CallbackData.FILTER_BACK)])
    return InlineKeyboardMarkup(keyboard)


def get_subscriptions_keyboard(
    auto_subscribe: bool,
    top_n: int,
) -> InlineKeyboardMarkup:
    """Меню подписок."""
    auto_status = "✓ ON" if auto_subscribe else "✗ OFF"

    keyboard = [
        [
            InlineKeyboardButton(
                f"Авто-подписка: {auto_status}",
                callback_data=CallbackData.SUB_AUTO_TOGGLE,
            )
        ],
        [
            InlineKeyboardButton(
                f"Top N: {top_n}",
                callback_data=CallbackData.SUB_TOP_N,
            )
        ],
        [InlineKeyboardButton("📝 Watchlist", callback_data=CallbackData.SUB_WATCHLIST)],
        [InlineKeyboardButton("◀️ Назад", callback_data=CallbackData.MENU)],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_top_n_keyboard(current: int) -> InlineKeyboardMarkup:
    """Выбор Top N."""
    values = [10, 25, 50]
    keyboard = []

    for val in values:
        mark = "✓ " if current == val else ""
        keyboard.append([
            InlineKeyboardButton(
                f"{mark}{val}",
                callback_data=f"{CallbackData.TOPN_PREFIX}{val}",
            )
        ])

    keyboard.append([InlineKeyboardButton("◀️ Назад", callback_data=CallbackData.SUB_BACK)])
    return InlineKeyboardMarkup(keyboard)


def get_watchlist_keyboard(symbols: list[str], page: int = 0, per_page: int = 5) -> InlineKeyboardMarkup:
    """Список символов в watchlist с пагинацией."""
    keyboard = []

    # Пагинация
    start = page * per_page
    end = start + per_page
    page_symbols = symbols[start:end]

    for symbol in page_symbols:
        keyboard.append([
            InlineKeyboardButton(
                f"❌ {symbol}",
                callback_data=f"{CallbackData.REMOVE_PREFIX}{symbol}",
            )
        ])

    # Навигация
    nav_buttons = []
    if page > 0:
        nav_buttons.append(
            InlineKeyboardButton("◀️", callback_data=f"{CallbackData.PAGE_PREFIX}{page - 1}")
        )
    if end < len(symbols):
        nav_buttons.append(
            InlineKeyboardButton("▶️", callback_data=f"{CallbackData.PAGE_PREFIX}{page + 1}")
        )
    if nav_buttons:
        keyboard.append(nav_buttons)

    keyboard.append([InlineKeyboardButton("➕ Добавить", callback_data=CallbackData.SUB_ADD)])
    keyboard.append([InlineKeyboardButton("◀️ Назад", callback_data=CallbackData.SUB_BACK)])

    return InlineKeyboardMarkup(keyboard)


def get_scan_results_keyboard() -> InlineKeyboardMarkup:
    """Кнопки после результатов скана."""
    keyboard = [
        [
            InlineKeyboardButton("📄 Показать ещё", callback_data=CallbackData.SCAN_MORE),
            InlineKeyboardButton("⏱ По TF", callback_data=CallbackData.SCAN_BY_TF),
        ],
        [InlineKeyboardButton("🏠 В меню", callback_data=CallbackData.MENU)],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_signal_keyboard(signal_id: int, symbol: str, timeframe: str) -> InlineKeyboardMarkup:
    """Кнопки под сигналом."""
    keyboard = [
        [
            InlineKeyboardButton(
                "✅ Я вошёл",
                callback_data=f"{CallbackData.SIGNAL_FOLLOW}{signal_id}",
            ),
            InlineKeyboardButton(
                "❌ Пропустить",
                callback_data=f"{CallbackData.SIGNAL_IGNORE}{signal_id}",
            ),
        ],
        [
            InlineKeyboardButton(
                "📊 Подробнее",
                callback_data=f"{CallbackData.SIGNAL_DETAILS}{signal_id}",
            )
        ],
        [
            InlineKeyboardButton(
                f"🔕 Отключить {symbol}",
                callback_data=f"{CallbackData.SIGNAL_DISABLE_SYMBOL}{symbol}",
            ),
            InlineKeyboardButton(
                f"🔕 Отключить {timeframe}",
                callback_data=f"{CallbackData.SIGNAL_DISABLE_TF}{timeframe}",
            ),
        ],
        [InlineKeyboardButton("⚙️ Настройки", callback_data=CallbackData.SETTINGS)],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_scan_no_signals_keyboard() -> InlineKeyboardMarkup:
    """Кнопки когда сигналов нет (быстрые действия)."""
    keyboard = [
        [
            InlineKeyboardButton("📉 Понизить Confidence", callback_data=CallbackData.QUICK_LOWER_CONF),
            InlineKeyboardButton("📉 Понизить R:R", callback_data=CallbackData.QUICK_LOWER_RR),
        ],
        [
            InlineKeyboardButton("⏱ По TF", callback_data=CallbackData.SCAN_BY_TF),
        ],
        [
            InlineKeyboardButton("⚙️ Настройки", callback_data=CallbackData.SETTINGS),
            InlineKeyboardButton("🏠 В меню", callback_data=CallbackData.MENU),
        ],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_scan_by_tf_keyboard() -> InlineKeyboardMarkup:
    """Кнопки на экране 'По TF'."""
    keyboard = [
        [InlineKeyboardButton("🔄 Сканировать снова", callback_data=CallbackData.SCAN_NOW)],
        [InlineKeyboardButton("🏠 В меню", callback_data=CallbackData.MENU)],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_signal_details_keyboard(symbol: str, timeframe: str) -> InlineKeyboardMarkup:
    """Кнопки под подробностями сигнала."""
    keyboard = [
        [
            InlineKeyboardButton(
                f"🔕 Отключить {symbol}",
                callback_data=f"{CallbackData.SIGNAL_DISABLE_SYMBOL}{symbol}",
            ),
            InlineKeyboardButton(
                f"🔕 Отключить {timeframe}",
                callback_data=f"{CallbackData.SIGNAL_DISABLE_TF}{timeframe}",
            ),
        ],
        [InlineKeyboardButton("🏠 В меню", callback_data=CallbackData.MENU)],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_back_to_menu_keyboard() -> InlineKeyboardMarkup:
    """Кнопка "Назад в меню"."""
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🏠 В меню", callback_data=CallbackData.MENU)]
    ])


def get_mode_selection_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура для выбора уровня интерфейса."""
    keyboard = [
        [
            InlineKeyboardButton(
                "🟢 Новичок",
                callback_data=CallbackData.MODE_LEVEL_BEGINNER,
            )
        ],
        [
            InlineKeyboardButton(
                "⚖️ Продвинутый",
                callback_data=CallbackData.MODE_LEVEL_ADVANCED,
            )
        ],
        [
            InlineKeyboardButton(
                "🔧 Профессионал",
                callback_data=CallbackData.MODE_LEVEL_PRO,
            )
        ],
        [InlineKeyboardButton("◀️ Назад", callback_data=CallbackData.SETTINGS)],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_analysis_mode_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура для выбора режима анализа."""
    keyboard = [
        [
            InlineKeyboardButton(
                "📊 Весь рынок",
                callback_data=CallbackData.ANALYSIS_MODE_MARKET,
            )
        ],
        [
            InlineKeyboardButton(
                "⭐ Выбранные пары",
                callback_data=CallbackData.ANALYSIS_MODE_WATCHLIST,
            )
        ],
        [
            InlineKeyboardButton(
                "🔄 Оба режима",
                callback_data=CallbackData.ANALYSIS_MODE_BOTH,
            )
        ],
        [InlineKeyboardButton("◀️ Назад", callback_data=CallbackData.SETTINGS)],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_watchlist_management_keyboard(is_active: bool = True) -> InlineKeyboardMarkup:
    """Клавиатура для управления watchlist."""
    active_text = "🔄 Выключить отслеживание" if is_active else "🔄 Включить отслеживание"
    keyboard = [
        [InlineKeyboardButton("➕ Добавить пару", callback_data=CallbackData.WATCHLIST_ADD)],
        [InlineKeyboardButton("➖ Удалить пару", callback_data=CallbackData.WATCHLIST_REMOVE)],
        [InlineKeyboardButton("📄 Показать список", callback_data=CallbackData.WATCHLIST_LIST)],
        [InlineKeyboardButton(active_text, callback_data=CallbackData.WATCHLIST_TOGGLE)],
        [InlineKeyboardButton("⚙️ Настроить таймфреймы", callback_data=CallbackData.WATCHLIST_TIMEFRAMES)],
        [InlineKeyboardButton("◀️ Назад", callback_data=CallbackData.WATCHLIST_BACK)],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_watchlist_symbols_keyboard(symbols: list[str], page: int = 0, per_page: int = 5) -> InlineKeyboardMarkup:
    """Список символов в watchlist с пагинацией."""
    keyboard = []

    # Пагинация
    start = page * per_page
    end = start + per_page
    page_symbols = symbols[start:end]

    for symbol in page_symbols:
        keyboard.append([
            InlineKeyboardButton(
                f"❌ {symbol}",
                callback_data=f"{CallbackData.WATCHLIST_REMOVE}{symbol}",
            )
        ])

    # Навигация
    nav_buttons = []
    if page > 0:
        nav_buttons.append(
            InlineKeyboardButton("◀️", callback_data=f"{CallbackData.PAGE_PREFIX}{page - 1}")
        )
    if end < len(symbols):
        nav_buttons.append(
            InlineKeyboardButton("▶️", callback_data=f"{CallbackData.PAGE_PREFIX}{page + 1}")
        )
    if nav_buttons:
        keyboard.append(nav_buttons)

    keyboard.append([InlineKeyboardButton("➕ Добавить", callback_data=CallbackData.WATCHLIST_ADD)])
    keyboard.append([InlineKeyboardButton("◀️ Назад", callback_data=CallbackData.WATCHLIST_BACK)])

    return InlineKeyboardMarkup(keyboard)


def get_scan_pair_keyboard(symbol: str, signal_id: int | None = None) -> InlineKeyboardMarkup:
    """Клавиатура после сканирования пары."""
    keyboard = []
    
    if signal_id:
        keyboard.append([
            InlineKeyboardButton(
                "✅ Я вошёл",
                callback_data=f"{CallbackData.SIGNAL_FOLLOW}{signal_id}",
            ),
            InlineKeyboardButton(
                "❌ Пропустить",
                callback_data=f"{CallbackData.SIGNAL_IGNORE}{signal_id}",
            ),
        ])
    
    keyboard.append([
        InlineKeyboardButton("🔄 Сканировать снова", callback_data=f"{CallbackData.SCAN_PAIR}{symbol}"),
    ])
    keyboard.append([InlineKeyboardButton("🏠 В меню", callback_data=CallbackData.MENU)])
    
    return InlineKeyboardMarkup(keyboard)

