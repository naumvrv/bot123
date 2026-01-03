"""
Signal Service.

Сервис для управления сигналами.
Не знает о Telegram, работает только с DTO и репозиториями.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any

from src.config import (
    Exchange,
    MarketType,
    RegimeTrend,
    RegimeVolatility,
    SignalDirection,
    get_logger,
)
from src.common.types import JsonObject
from src.storage.database import get_async_session
from src.storage.repositories.signal_repo import SignalRepository
from src.storage.repositories.user_signal_action_repository import UserSignalActionRepository
from src.storage.repositories.user_repo import UserRepository

logger = get_logger(__name__)


@dataclass
class SignalDataDTO:
    """DTO для данных сигнала."""
    id: int
    exchange: Exchange
    market_type: MarketType
    symbol: str
    timeframe: str
    direction: SignalDirection
    entry_price: Decimal
    entry_zone_low: Decimal
    entry_zone_high: Decimal
    stop_loss: Decimal
    tp1: Decimal
    tp2: Decimal
    tp3: Decimal
    risk_reward: float
    confidence: float
    regime_trend: RegimeTrend
    regime_volatility: RegimeVolatility
    reason: list[str]
    model_version: str
    is_active: bool
    created_at: datetime


@dataclass
class SaveSignalRequest:
    """Запрос на сохранение сигнала."""
    exchange: Exchange
    market_type: MarketType
    symbol: str
    timeframe: str
    direction: SignalDirection
    entry_price: Decimal
    entry_zone_low: Decimal
    entry_zone_high: Decimal
    stop_loss: Decimal
    tp1: Decimal
    tp2: Decimal
    tp3: Decimal
    risk_reward: float
    confidence: float
    regime_trend: RegimeTrend
    regime_volatility: RegimeVolatility
    reason: list[str] = field(default_factory=list)
    model_version: str = "unknown"
    features_snapshot: JsonObject | None = None


@dataclass
class SaveSignalResponse:
    """Ответ на сохранение сигнала."""
    success: bool
    signal_id: int | None = None
    error: str | None = None


@dataclass
class GetSignalsHistoryRequest:
    """Запрос на получение истории сигналов."""
    tg_user_id: int
    exchange: Exchange | None = None
    market_type: MarketType | None = None
    start: datetime | None = None
    end: datetime | None = None
    limit: int = 100


@dataclass
class GetSignalsHistoryResponse:
    """Ответ с историей сигналов."""
    success: bool
    signals: list[SignalDataDTO] = field(default_factory=list)
    error: str | None = None


@dataclass
class RecordSignalActionRequest:
    """Запрос на запись действия пользователя по сигналу."""
    tg_user_id: int
    signal_id: int
    action: str  # "FOLLOW" | "IGNORE"


@dataclass
class RecordSignalActionResponse:
    """Ответ на запись действия."""
    success: bool
    error: str | None = None


class SignalService:
    """
    Сервис для управления сигналами.
    
    Предоставляет бизнес-логику для:
    - Сохранения сигналов
    - Получения истории сигналов
    - Записи действий пользователя (FOLLOW/IGNORE)
    """

    async def save_signal(self, request: SaveSignalRequest) -> SaveSignalResponse:
        """
        Сохранить сигнал в базу данных.
        
        Args:
            request: данные сигнала
            
        Returns:
            Ответ с ID сохраненного сигнала
        """
        try:
            async with get_async_session() as session:
                signal_repo = SignalRepository(session)
                signal = await signal_repo.create_or_update_signal(
                    exchange=request.exchange,
                    market_type=request.market_type,
                    symbol=request.symbol,
                    timeframe=request.timeframe,
                    direction=request.direction,
                    entry_price=request.entry_price,
                    entry_zone_low=request.entry_zone_low,
                    entry_zone_high=request.entry_zone_high,
                    stop_loss=request.stop_loss,
                    tp1=request.tp1,
                    tp2=request.tp2,
                    tp3=request.tp3,
                    risk_reward=request.risk_reward,
                    confidence=request.confidence,
                    regime_trend=request.regime_trend,
                    regime_volatility=request.regime_volatility,
                    reason=request.reason,
                    model_version=request.model_version,
                    features_snapshot=request.features_snapshot,
                )
                
                return SaveSignalResponse(
                    success=True,
                    signal_id=signal.id,
                )
        
        except Exception as e:
            logger.error(f"Error saving signal {request.symbol} {request.timeframe}: {e}", exc_info=True)
            return SaveSignalResponse(
                success=False,
                error=str(e),
            )

    async def get_signals_history(
        self, request: GetSignalsHistoryRequest
    ) -> GetSignalsHistoryResponse:
        """
        Получить историю сигналов.
        
        Args:
            request: параметры запроса
            
        Returns:
            Ответ с историей сигналов
        """
        try:
            async with get_async_session() as session:
                signal_repo = SignalRepository(session)
                signals = await signal_repo.get_signals_history(
                    exchange=request.exchange,
                    market_type=request.market_type,
                    start=request.start,
                    end=request.end,
                    limit=request.limit,
                )
                
                signals_dto = [
                    SignalDataDTO(
                        id=s.id,
                        exchange=s.exchange,
                        market_type=s.market_type,
                        symbol=s.symbol,
                        timeframe=s.timeframe,
                        direction=s.direction,
                        entry_price=s.entry_price,
                        entry_zone_low=s.entry_zone_low,
                        entry_zone_high=s.entry_zone_high,
                        stop_loss=s.stop_loss,
                        tp1=s.tp1,
                        tp2=s.tp2,
                        tp3=s.tp3,
                        risk_reward=s.risk_reward,
                        confidence=s.confidence,
                        regime_trend=s.regime_trend,
                        regime_volatility=s.regime_volatility,
                        reason=s.reason,
                        model_version=s.model_version,
                        is_active=s.is_active,
                        created_at=s.created_at,
                    )
                    for s in signals
                ]
                
                return GetSignalsHistoryResponse(
                    success=True,
                    signals=signals_dto,
                )
        
        except Exception as e:
            logger.error(f"Error getting signals history: {e}", exc_info=True)
            return GetSignalsHistoryResponse(
                success=False,
                error=str(e),
            )

    async def record_signal_action(
        self, request: RecordSignalActionRequest
    ) -> RecordSignalActionResponse:
        """
        Записать действие пользователя по сигналу.
        
        Args:
            request: данные действия (FOLLOW/IGNORE)
            
        Returns:
            Ответ с результатом
        """
        try:
            async with get_async_session() as session:
                user_repo = UserRepository(session)
                user = await user_repo.get_by_tg_id(request.tg_user_id)
                
                if not user:
                    return RecordSignalActionResponse(
                        success=False,
                        error="User not found",
                    )
                
                action_repo = UserSignalActionRepository(session)
                await action_repo.create_action(
                    user_id=user.id,
                    signal_id=request.signal_id,
                    action=request.action,
                )
                
                return RecordSignalActionResponse(success=True)
        
        except Exception as e:
            logger.error(f"Error recording signal action: {e}", exc_info=True)
            return RecordSignalActionResponse(
                success=False,
                error=str(e),
            )

    async def disable_symbol_subscription(
        self, tg_user_id: int, symbol: str
    ) -> bool:
        """
        Отключить уведомления для символа (mute).
        
        Args:
            tg_user_id: Telegram user ID
            symbol: символ для отключения
            
        Returns:
            True если успешно
        """
        try:
            async with get_async_session() as session:
                user_repo = UserRepository(session)
                await user_repo.set_subscription_enabled(tg_user_id, symbol, is_enabled=False)
                return True
        except Exception as e:
            logger.error(f"Error disabling symbol subscription: {e}", exc_info=True)
            return False

