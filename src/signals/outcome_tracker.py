"""
Отслеживание исходов сигналов для калибровки модели.

Проверяет сигналы спустя horizon времени и определяет:
- TP hit (успех)
- SL hit (убыток)
- expired (ни TP, ни SL не сработали)
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from src.config import (
    Exchange,
    MarketType,
    TimeframeConfig,
    get_logger,
    get_settings,
)
from src.config.error_logging import log_signal_error
from src.data.collectors import get_collector
from src.storage import SignalRepository, get_async_session
from src.storage.models import Signal
from src.storage.retry import retry_db_operation

logger = get_logger(__name__)


class OutcomeTracker:
    """Трекер исходов сигналов."""

    def __init__(self) -> None:
        self.settings = get_settings()

    @retry_db_operation()
    async def check_pending_signals(self, max_signals: int = 50) -> dict[str, int]:
        """
        Проверить pending сигналы и обновить их outcomes.
        
        Returns:
            Статистика: {"checked": N, "tp": N, "sl": N, "expired": N, "errors": N}
        """
        stats = {"checked": 0, "tp": 0, "sl": 0, "expired": 0, "errors": 0}

        async with get_async_session() as session:
            repo = SignalRepository(session)

            # Получаем сигналы без outcome, созданные достаточно давно
            signals = await repo.get_signals_for_outcome_check(
                min_age_minutes=60,  # минимум 1 час назад
                limit=max_signals
            )

            if not signals:
                logger.debug("No pending signals to check")
                return stats

            logger.info(f"Checking outcomes for {len(signals)} signals")

            for signal in signals:
                try:
                    outcome = await self._check_signal_outcome(signal)
                    if outcome:
                        await repo.update_signal_outcome(
                            signal_id=signal.id,
                            outcome=outcome["outcome"],
                            actual_pnl_pct=outcome["pnl_pct"],
                            exit_price=outcome.get("exit_price"),
                            exit_time=outcome.get("exit_time"),
                        )
                        stats["checked"] += 1
                        stats[outcome["outcome"]] += 1
                except Exception as e:
                    log_signal_error(
                        e,
                        signal_id=signal.id,
                        symbol=signal.symbol,
                        timeframe=signal.timeframe,
                    )
                    stats["errors"] += 1

        logger.info(f"Outcome check complete: {stats}")
        return stats

    async def _check_signal_outcome(self, signal: Signal) -> dict[str, Any] | None:
        """
        Проверить исход одного сигнала.
        
        Returns:
            {"outcome": "tp|sl|expired", "pnl_pct": float, "exit_price": Decimal, "exit_time": datetime}
            или None если еще рано проверять
        """
        # Получаем horizon для таймфрейма
        horizon = TimeframeConfig.get_horizon(signal.timeframe)

        # Рассчитываем когда должен закончиться horizon
        from src.config import TIMEFRAME_MINUTES
        tf_minutes = TIMEFRAME_MINUTES.get(signal.timeframe, 60)
        
        # Убеждаемся, что created_at timezone-naive (как в БД)
        created_at_naive = signal.created_at
        if created_at_naive.tzinfo is not None:
            created_at_naive = created_at_naive.replace(tzinfo=None)
        
        horizon_end = created_at_naive + timedelta(minutes=tf_minutes * horizon)

        # Если еще не прошло horizon времени, пропускаем
        now_naive = datetime.now(UTC).replace(tzinfo=None)
        if now_naive < horizon_end:
            return None

        # Получаем свечи после entry
        collector = get_collector(Exchange(signal.exchange))

        try:
            # Fetch candles from entry time to horizon_end + буфер
            candles = await collector.fetch_ohlcv(
                symbol=signal.symbol,
                timeframe=signal.timeframe,
                market_type=MarketType(signal.market_type),
                since=signal.created_at,
                limit=horizon + 5,  # немного с запасом
            )

            if not candles or len(candles) < 2:
                # Недостаточно данных, помечаем как expired
                return {
                    "outcome": "expired",
                    "pnl_pct": 0.0,
                    "exit_price": signal.entry_price,
                    "exit_time": horizon_end,
                }

            # Проверяем TP и SL
            entry = float(signal.entry_price)
            tp = float(signal.take_profit)
            sl = float(signal.stop_loss)
            direction = signal.direction

            tp_hit_idx = None
            sl_hit_idx = None

            for i, candle in enumerate(candles[1:], start=1):  # skip первую свечу (entry)
                high = float(candle.high)
                low = float(candle.low)

                if direction == "BUY":
                    if tp_hit_idx is None and high >= tp:
                        tp_hit_idx = i
                    if sl_hit_idx is None and low <= sl:
                        sl_hit_idx = i
                elif direction == "SELL":
                    if tp_hit_idx is None and low <= tp:
                        tp_hit_idx = i
                    if sl_hit_idx is None and high >= sl:
                        sl_hit_idx = i

            # Определяем outcome
            if tp_hit_idx is not None and (sl_hit_idx is None or tp_hit_idx <= sl_hit_idx):
                # TP hit first
                outcome = "tp"
                exit_price = tp
                # P&L в процентах
                if direction == "BUY":
                    pnl_pct = ((tp - entry) / entry) * 100
                else:
                    pnl_pct = ((entry - tp) / entry) * 100
                exit_time = candles[tp_hit_idx].timestamp

            elif sl_hit_idx is not None:
                # SL hit first (or only SL hit)
                outcome = "sl"
                exit_price = sl
                if direction == "BUY":
                    pnl_pct = ((sl - entry) / entry) * 100
                else:
                    pnl_pct = ((entry - sl) / entry) * 100
                exit_time = candles[sl_hit_idx].timestamp

            else:
                # Neither hit
                outcome = "expired"
                # Используем последнюю свечу как exit
                last_candle = candles[-1]
                exit_price = float(last_candle.close)
                if direction == "BUY":
                    pnl_pct = ((exit_price - entry) / entry) * 100
                else:
                    pnl_pct = ((entry - exit_price) / entry) * 100
                exit_time = last_candle.timestamp

            return {
                "outcome": outcome,
                "pnl_pct": round(pnl_pct, 2),
                "exit_price": Decimal(str(exit_price)),
                "exit_time": exit_time,
            }

        except Exception as e:
            logger.error(f"Error fetching candles for signal {signal.id}: {e}")
            # При ошибке помечаем как expired
            return {
                "outcome": "expired",
                "pnl_pct": 0.0,
                "exit_price": signal.entry_price,
                "exit_time": horizon_end,
            }




