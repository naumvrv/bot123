"""
Репозиторий для работы с UserSignalAction.
"""
from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.storage.models import Signal, UserSignalAction


class UserSignalActionRepository:
    """Репозиторий для UserSignalAction."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_action(
        self,
        user_id: int,
        signal_id: int,
        action: str,
    ) -> UserSignalAction:
        """
        Создать действие пользователя по сигналу.
        
        Args:
            user_id: ID пользователя
            signal_id: ID сигнала
            action: "FOLLOW" | "IGNORE"
            
        Returns:
            UserSignalAction
        """
        # Проверяем, есть ли уже действие
        existing = await self.get_action(user_id, signal_id)
        if existing:
            existing.action = action
            return existing

        user_action = UserSignalAction(
            user_id=user_id,
            signal_id=signal_id,
            action=action,
        )
        self.session.add(user_action)
        await self.session.flush()
        return user_action

    async def get_action(
        self,
        user_id: int,
        signal_id: int,
    ) -> UserSignalAction | None:
        """
        Получить действие пользователя по сигналу.
        
        Args:
            user_id: ID пользователя
            signal_id: ID сигнала
            
        Returns:
            UserSignalAction или None
        """
        stmt = (
            select(UserSignalAction)
            .where(
                UserSignalAction.user_id == user_id,
                UserSignalAction.signal_id == signal_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_user_actions(
        self,
        user_id: int,
        action: str | None = None,
    ) -> Sequence[UserSignalAction]:
        """
        Получить все действия пользователя.
        
        Args:
            user_id: ID пользователя
            action: фильтр по действию ("FOLLOW" | "IGNORE") или None для всех
            
        Returns:
            Список UserSignalAction
        """
        stmt = select(UserSignalAction).where(UserSignalAction.user_id == user_id)
        if action:
            stmt = stmt.where(UserSignalAction.action == action)
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def get_followed_signals(
        self,
        user_id: int,
    ) -> Sequence[Signal]:
        """
        Получить сигналы, на которые пользователь подписался (FOLLOW).
        
        Args:
            user_id: ID пользователя
            
        Returns:
            Список Signal
        """
        stmt = (
            select(Signal)
            .join(UserSignalAction)
            .where(
                UserSignalAction.user_id == user_id,
                UserSignalAction.action == "FOLLOW",
            )
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()



