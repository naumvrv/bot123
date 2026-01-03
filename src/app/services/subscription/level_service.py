"""
Subscription Level Service.

Сервис для работы с уровнями подписки (FREE/PREMIUM/PRO).
Ограничения и проверки доступа.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from src.config import MarketType, SubscriptionLevel, get_logger

if TYPE_CHECKING:
    pass

logger = get_logger(__name__)


@dataclass
class SubscriptionLimits:
    """Ограничения по уровню подписки."""
    
    # Рынки
    allowed_markets: list[MarketType]
    futures_allowed: bool
    all_futures_allowed: bool  # Все типы фьючерсов или только ограниченные
    
    # Функции
    whale_context_enabled: bool
    full_risk_engine: bool  # Полный Risk Engine или упрощённый
    meta_control_enabled: bool
    
    # Задержка
    has_delay: bool  # Есть ли задержка в сигналах
    
    # Количество подписок
    max_subscriptions: int | None  # None = без ограничений


class SubscriptionLevelService:
    """Сервис для работы с уровнями подписки."""
    
    # Ограничения по уровням
    LEVEL_LIMITS: dict[SubscriptionLevel, SubscriptionLimits] = {
        SubscriptionLevel.FREE: SubscriptionLimits(
            allowed_markets=[MarketType.SPOT],
            futures_allowed=False,
            all_futures_allowed=False,
            whale_context_enabled=False,
            full_risk_engine=False,
            meta_control_enabled=False,
            has_delay=True,
            max_subscriptions=5,  # Ограничение для FREE
        ),
        SubscriptionLevel.PREMIUM: SubscriptionLimits(
            allowed_markets=[MarketType.SPOT, MarketType.USDT_M],
            futures_allowed=True,
            all_futures_allowed=False,  # Только USDT-M, не PERPETUAL
            whale_context_enabled=True,
            full_risk_engine=False,
            meta_control_enabled=False,
            has_delay=False,
            max_subscriptions=None,  # Без ограничений
        ),
        SubscriptionLevel.PRO: SubscriptionLimits(
            allowed_markets=[MarketType.SPOT, MarketType.USDT_M, MarketType.PERPETUAL, MarketType.COIN_M],
            futures_allowed=True,
            all_futures_allowed=True,
            whale_context_enabled=True,
            full_risk_engine=True,
            meta_control_enabled=True,
            has_delay=False,
            max_subscriptions=None,  # Без ограничений
        ),
    }
    
    @classmethod
    def get_limits(cls, level: SubscriptionLevel) -> SubscriptionLimits:
        """
        Получить ограничения для уровня подписки.
        
        Args:
            level: уровень подписки
            
        Returns:
            SubscriptionLimits
        """
        return cls.LEVEL_LIMITS.get(level, cls.LEVEL_LIMITS[SubscriptionLevel.FREE])
    
    @classmethod
    def is_market_allowed(cls, level: SubscriptionLevel, market_type: MarketType) -> bool:
        """
        Проверить, разрешён ли рынок для уровня подписки.
        
        Args:
            level: уровень подписки
            market_type: тип рынка
            
        Returns:
            True если рынок разрешён
        """
        limits = cls.get_limits(level)
        return market_type in limits.allowed_markets
    
    @classmethod
    def is_futures_allowed(cls, level: SubscriptionLevel, market_type: MarketType) -> bool:
        """
        Проверить, разрешены ли фьючерсы для уровня подписки.
        
        Args:
            level: уровень подписки
            market_type: тип рынка (для проверки конкретного типа фьючерсов)
            
        Returns:
            True если фьючерсы разрешены
        """
        limits = cls.get_limits(level)
        
        if not limits.futures_allowed:
            return False
        
        if market_type == MarketType.SPOT:
            return True  # Спот всегда разрешён
        
        # Для фьючерсов проверяем конкретный тип
        if market_type == MarketType.USDT_M:
            return True  # USDT-M разрешён для PREMIUM и PRO
        
        if market_type in (MarketType.PERPETUAL, MarketType.COIN_M):
            return limits.all_futures_allowed  # Только для PRO
        
        return False
    
    @classmethod
    def is_whale_context_enabled(cls, level: SubscriptionLevel) -> bool:
        """Проверить, включён ли Whale Context для уровня."""
        limits = cls.get_limits(level)
        return limits.whale_context_enabled
    
    @classmethod
    def has_full_risk_engine(cls, level: SubscriptionLevel) -> bool:
        """Проверить, включён ли полный Risk Engine для уровня."""
        limits = cls.get_limits(level)
        return limits.full_risk_engine
    
    @classmethod
    def is_meta_control_enabled(cls, level: SubscriptionLevel) -> bool:
        """Проверить, включён ли Meta Control для уровня."""
        limits = cls.get_limits(level)
        return limits.meta_control_enabled
    
    @classmethod
    def has_delay(cls, level: SubscriptionLevel) -> bool:
        """Проверить, есть ли задержка в сигналах для уровня."""
        limits = cls.get_limits(level)
        return limits.has_delay
    
    @classmethod
    def get_max_subscriptions(cls, level: SubscriptionLevel) -> int | None:
        """Получить максимальное количество подписок для уровня."""
        limits = cls.get_limits(level)
        return limits.max_subscriptions
    
    @classmethod
    def get_default_level(cls) -> SubscriptionLevel:
        """Получить уровень по умолчанию (для новых пользователей)."""
        return SubscriptionLevel.FREE

