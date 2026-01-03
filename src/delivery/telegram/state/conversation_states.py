"""
Состояния для conversation handlers.

Определяет все возможные состояния пользователей в диалогах.
"""
from enum import Enum


class ConversationState(str, Enum):
    """Состояния conversation handlers."""

    # Начальное состояние
    IDLE = "idle"
    
    # Ожидание ввода символа для сканирования
    WAITING_SYMBOL = "waiting_symbol"
    
    # Ожидание ввода символа для watchlist
    WAITING_WATCHLIST_SYMBOL = "waiting_watchlist_symbol"
    
    # Ожидание ввода пары для сканирования
    WAITING_SCAN_PAIR = "waiting_scan_pair"
    
    # Настройки - выбор биржи
    SETTINGS_CHOOSING_EXCHANGE = "settings_choosing_exchange"
    
    # Настройки - выбор типа рынка
    SETTINGS_CHOOSING_MARKET = "settings_choosing_market"
    
    # Настройки - выбор режима
    SETTINGS_CHOOSING_MODE = "settings_choosing_mode"
    
    # Настройки - выбор таймфреймов
    SETTINGS_CHOOSING_TIMEFRAMES = "settings_choosing_timeframes"
    
    # Настройки - выбор Top N
    SETTINGS_CHOOSING_TOP_N = "settings_choosing_top_n"
    
    # Настройки - выбор confidence
    SETTINGS_CHOOSING_CONFIDENCE = "settings_choosing_confidence"
    
    # Настройки - выбор min R:R
    SETTINGS_CHOOSING_MIN_RR = "settings_choosing_min_rr"


# Маппинг событий на состояния
STATE_TRANSITIONS: dict[str, dict[str, str]] = {
    ConversationState.IDLE: {
        "start_scan_pair": ConversationState.WAITING_SCAN_PAIR,
        "start_watchlist_add": ConversationState.WAITING_WATCHLIST_SYMBOL,
        "start_settings": ConversationState.SETTINGS_CHOOSING_EXCHANGE,
    },
    ConversationState.WAITING_SCAN_PAIR: {
        "symbol_received": ConversationState.IDLE,
        "cancel": ConversationState.IDLE,
    },
    ConversationState.WAITING_WATCHLIST_SYMBOL: {
        "symbol_received": ConversationState.IDLE,
        "cancel": ConversationState.IDLE,
    },
    ConversationState.SETTINGS_CHOOSING_EXCHANGE: {
        "exchange_selected": ConversationState.SETTINGS_CHOOSING_MARKET,
        "cancel": ConversationState.IDLE,
    },
    ConversationState.SETTINGS_CHOOSING_MARKET: {
        "market_selected": ConversationState.SETTINGS_CHOOSING_MODE,
        "cancel": ConversationState.IDLE,
    },
    ConversationState.SETTINGS_CHOOSING_MODE: {
        "mode_selected": ConversationState.IDLE,
        "cancel": ConversationState.IDLE,
    },
}


