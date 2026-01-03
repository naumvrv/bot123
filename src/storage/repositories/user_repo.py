"""
Репозиторий для работы с пользователями.
"""
from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.config import Exchange, FrequencyProfile, MarketType, SelectionMode
from src.storage.models import User, UserSettings, UserSubscription


class UserRepository:
    """
    Репозиторий для User, UserSettings, UserSubscription.
    
    Предоставляет type-safe методы для работы с пользователями и их настройками.
    Все операции асинхронные и используют SQLAlchemy AsyncSession.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ==================== User ====================

    async def get_by_tg_id(self, tg_user_id: int) -> User | None:
        """Получить пользователя по Telegram ID."""
        stmt = (
            select(User)
            .where(User.tg_user_id == tg_user_id)
            .options(selectinload(User.settings), selectinload(User.subscriptions))
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_or_create(
        self,
        tg_user_id: int,
        username: str | None = None,
        first_name: str | None = None,
        last_name: str | None = None,
    ) -> tuple[User, bool]:
        """
        Получить или создать пользователя.
        
        Идемпотентная операция: обрабатывает race conditions через IntegrityError.

        Returns:
            (user, created): кортеж с пользователем и флагом создания
        """
        user = await self.get_by_tg_id(tg_user_id)
        if user:
            return user, False

        user = User(
            tg_user_id=tg_user_id,
            username=username,
            first_name=first_name,
            last_name=last_name,
        )
        # Создаём настройки по умолчанию
        user.settings = UserSettings()

        self.session.add(user)
        try:
            await self.session.flush()
            return user, True
        except IntegrityError:
            # Race condition: другой процесс создал пользователя
            await self.session.rollback()
            user = await self.get_by_tg_id(tg_user_id)
            if user:
                return user, False
            raise  # Неизвестная ошибка

    async def get_all_active(self) -> Sequence[User]:
        """Получить всех активных пользователей."""
        stmt = (
            select(User)
            .where(User.is_active == True)
            .options(selectinload(User.settings), selectinload(User.subscriptions))
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def deactivate(self, tg_user_id: int) -> bool:
        """Деактивировать пользователя."""
        user = await self.get_by_tg_id(tg_user_id)
        if not user:
            return False
        user.is_active = False
        return True

    # ==================== UserSettings ====================

    async def update_settings(
        self,
        tg_user_id: int,
        *,
        exchange: Exchange | None = None,
        market_type: MarketType | None = None,
        selection_mode: SelectionMode | None = None,
        timeframes: list[str] | None = None,
        frequency_profile: FrequencyProfile | None = None,
        confidence_threshold: float | None = None,
        min_rr: float | None = None,
        regime_filter_enabled: bool | None = None,
        auto_subscribe: bool | None = None,
        top_n: int | None = None,
    ) -> UserSettings | None:
        """Обновить настройки пользователя."""
        user = await self.get_by_tg_id(tg_user_id)
        if not user or not user.settings:
            return None

        settings = user.settings
        if exchange is not None:
            settings.exchange = exchange
        if market_type is not None:
            settings.market_type = market_type
        if selection_mode is not None:
            settings.selection_mode = selection_mode
        if timeframes is not None:
            settings.timeframes = timeframes
        if frequency_profile is not None:
            settings.frequency_profile = frequency_profile
        if confidence_threshold is not None:
            settings.confidence_threshold = confidence_threshold
        if min_rr is not None:
            settings.min_rr = min_rr
        if regime_filter_enabled is not None:
            settings.regime_filter_enabled = regime_filter_enabled
        if auto_subscribe is not None:
            settings.auto_subscribe = auto_subscribe
        if top_n is not None:
            settings.top_n = top_n

        return settings

    # ==================== UserSubscription ====================

    async def get_subscriptions(self, tg_user_id: int) -> Sequence[UserSubscription]:
        """Получить подписки пользователя."""
        user = await self.get_by_tg_id(tg_user_id)
        if not user:
            return []
        return user.subscriptions

    async def add_subscription(
        self,
        tg_user_id: int,
        symbol: str,
        timeframes_override: list[str] | None = None,
    ) -> UserSubscription | None:
        """Добавить подписку."""
        user = await self.get_by_tg_id(tg_user_id)
        if not user:
            return None

        # Проверяем, нет ли уже такой подписки
        for sub in user.subscriptions:
            if sub.symbol == symbol:
                sub.is_enabled = True
                sub.timeframes_override = timeframes_override
                return sub

        subscription = UserSubscription(
            user_id=user.id,
            symbol=symbol,
            timeframes_override=timeframes_override,
        )
        self.session.add(subscription)
        await self.session.flush()
        return subscription

    async def remove_subscription(self, tg_user_id: int, symbol: str) -> bool:
        """Удалить (деактивировать) подписку."""
        user = await self.get_by_tg_id(tg_user_id)
        if not user:
            return False

        for sub in user.subscriptions:
            if sub.symbol == symbol:
                sub.is_enabled = False
                return True
        return False

    async def set_subscription_enabled(
        self,
        tg_user_id: int,
        symbol: str,
        is_enabled: bool,
    ) -> UserSubscription | None:
        """
        Установить статус подписки (включить/выключить).
        
        Если подписки не существует — создаёт её.
        Используется для mute/unmute символа.
        """
        user = await self.get_by_tg_id(tg_user_id)
        if not user:
            return None

        # Ищем существующую подписку
        for sub in user.subscriptions:
            if sub.symbol == symbol:
                sub.is_enabled = is_enabled
                return sub

        # Если нет — создаём новую с нужным статусом
        subscription = UserSubscription(
            user_id=user.id,
            symbol=symbol,
            is_enabled=is_enabled,
        )
        self.session.add(subscription)
        await self.session.flush()
        return subscription

    async def get_users_subscribed_to(
        self,
        symbol: str,
        exchange: Exchange,
        market_type: MarketType,
    ) -> Sequence[User]:
        """
        Получить пользователей, подписанных на символ.
        
        Логика:
        - Явная подписка с is_enabled=True → включить
        - Явная подписка с is_enabled=False → исключить (muted)
        - auto_subscribe=True И нет явной подписки на символ → включить
        """
        # Получаем всех активных пользователей с нужными настройками
        stmt = (
            select(User)
            .join(User.settings)
            .where(
                User.is_active == True,
                UserSettings.exchange == exchange,
                UserSettings.market_type == market_type,
            )
            .options(selectinload(User.settings), selectinload(User.subscriptions))
        )
        result = await self.session.execute(stmt)
        all_users = result.scalars().all()

        # Фильтруем на Python (более точная логика)
        subscribed_users = []
        for user in all_users:
            # Ищем явную подписку на символ
            explicit_sub = None
            for sub in user.subscriptions:
                if sub.symbol == symbol:
                    explicit_sub = sub
                    break

            if explicit_sub is not None:
                # Есть явная подписка — используем её статус
                if explicit_sub.is_enabled:
                    subscribed_users.append(user)
                # Если is_enabled=False — это mute, пропускаем
            elif user.settings.auto_subscribe:
                # Нет явной подписки, но включена авто-подписка
                subscribed_users.append(user)

        return subscribed_users

