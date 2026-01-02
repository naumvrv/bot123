"""
Бэктестинг торговых сигналов с реалистичной моделью издержек.

Включает:
- Комиссии (maker/taker)
- Проскальзывание
- Спред
- Funding rate для перпетуалов
- Детализация по TF/regime/symbol_group/exchange
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from enum import IntEnum
from typing import Any

import numpy as np
import pandas as pd

from src.analysis.indicators.core import calculate_atr
from src.backtesting.labeling import Label
from src.config import SignalDirection, TimeframeConfig, get_logger, get_settings

logger = get_logger(__name__)


@dataclass
class CostModel:
    """
    Модель торговых издержек.
    
    Все значения в процентах (0.04 = 0.04%).
    """

    commission_pct: float = 0.04      # Комиссия на сторону (taker)
    slippage_pct: float = 0.02        # Проскальзывание
    spread_pct: float = 0.01          # Полуспред (half-spread)
    funding_rate_8h: float = 0.01     # Funding rate за 8 часов (только для перпетуалов)

    # Применять ли funding (для spot = False)
    apply_funding: bool = True

    @classmethod
    def from_settings(cls) -> CostModel:
        """Создать из настроек."""
        settings = get_settings()
        return cls(
            commission_pct=settings.backtest_commission_pct,
            slippage_pct=settings.backtest_slippage_pct,
            spread_pct=settings.backtest_spread_pct,
            funding_rate_8h=settings.backtest_funding_rate_8h,
        )

    @classmethod
    def zero(cls) -> CostModel:
        """Нулевые издержки (для сравнения)."""
        return cls(
            commission_pct=0.0,
            slippage_pct=0.0,
            spread_pct=0.0,
            funding_rate_8h=0.0,
            apply_funding=False,
        )

    def total_entry_cost_pct(self) -> float:
        """Общие издержки на вход."""
        return self.commission_pct + self.slippage_pct + self.spread_pct

    def total_exit_cost_pct(self) -> float:
        """Общие издержки на выход."""
        return self.commission_pct + self.slippage_pct + self.spread_pct

    def total_round_trip_pct(self) -> float:
        """Общие издержки на полный цикл (вход + выход)."""
        return self.total_entry_cost_pct() + self.total_exit_cost_pct()

    def funding_cost_pct(self, holding_hours: float) -> float:
        """Стоимость funding за время удержания."""
        if not self.apply_funding:
            return 0.0
        # Funding берётся каждые 8 часов
        funding_periods = holding_hours / 8.0
        return self.funding_rate_8h * funding_periods


@dataclass
class Trade:
    """Одна сделка."""

    entry_time: datetime
    exit_time: datetime | None
    direction: SignalDirection
    entry_price: float
    exit_price: float | None
    stop_loss: float
    take_profit: float
    pnl_pct: float | None  # % P&L (gross, без издержек)
    outcome: str  # "tp", "sl", "open"

    # Издержки и net P&L
    costs_pct: float = 0.0            # Общие издержки в %
    net_pnl_pct: float | None = None  # P&L после издержек

    # Контекст для breakdown
    symbol: str | None = None
    timeframe: str | None = None
    regime_trend: int | None = None       # 1=UP, -1=DOWN, 0=RANGE
    regime_volatility: int | None = None  # 1=HIGH, -1=LOW, 0=NORMAL
    symbol_group: int | None = None       # 0=BTC, 1=ETH, 2=MAJOR_ALT, 3=ALT
    exchange: str | None = None
    holding_hours: float = 0.0            # Время удержания в часах


@dataclass
class BreakdownStats:
    """Статистика для одного сегмента (TF/regime/symbol_group/exchange)."""

    count: int = 0
    wins: int = 0
    losses: int = 0
    winrate: float = 0.0
    gross_pnl: float = 0.0       # Сумма gross P&L
    net_pnl: float = 0.0         # Сумма net P&L
    total_costs: float = 0.0     # Сумма издержек
    avg_gross_pnl: float = 0.0
    avg_net_pnl: float = 0.0
    profit_factor: float | None = None
    expectancy: float = 0.0      # Net expectancy

    def to_dict(self) -> dict[str, Any]:
        return {
            "count": self.count,
            "wins": self.wins,
            "losses": self.losses,
            "winrate": round(self.winrate, 4),
            "gross_pnl": round(self.gross_pnl, 4),
            "net_pnl": round(self.net_pnl, 4),
            "total_costs": round(self.total_costs, 4),
            "avg_gross_pnl": round(self.avg_gross_pnl, 4),
            "avg_net_pnl": round(self.avg_net_pnl, 4),
            "profit_factor": round(self.profit_factor, 4) if self.profit_factor else None,
            "expectancy": round(self.expectancy, 4),
        }


@dataclass
class BacktestResult:
    """Результаты бэктеста с детализацией."""

    total_trades: int
    winning_trades: int
    losing_trades: int
    hold_trades: int

    # Gross metrics (без издержек)
    winrate: float
    avg_pnl: float           # Gross
    avg_win: float
    avg_loss: float
    profit_factor: float | None
    expectancy: float        # Gross expectancy
    max_drawdown: float
    avg_rr: float

    # Net metrics (с издержками)
    avg_net_pnl: float = 0.0
    net_profit_factor: float | None = None
    net_expectancy: float = 0.0
    total_costs_pct: float = 0.0
    avg_costs_per_trade: float = 0.0

    trades: list[Trade] = field(default_factory=list)

    # Детализация по разным разрезам
    by_timeframe: dict[str, BreakdownStats] = field(default_factory=dict)
    by_regime: dict[str, BreakdownStats] = field(default_factory=dict)
    by_symbol_group: dict[str, BreakdownStats] = field(default_factory=dict)
    by_exchange: dict[str, BreakdownStats] = field(default_factory=dict)
    by_direction: dict[str, BreakdownStats] = field(default_factory=dict)

    # Метаданные
    cost_model: CostModel | None = None
    backtest_start: datetime | None = None
    backtest_end: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        """Преобразовать в словарь."""
        return {
            "total_trades": self.total_trades,
            "winning_trades": self.winning_trades,
            "losing_trades": self.losing_trades,
            "hold_trades": self.hold_trades,
            "winrate": round(self.winrate, 4),
            # Gross
            "avg_pnl": round(self.avg_pnl, 4),
            "avg_win": round(self.avg_win, 4),
            "avg_loss": round(self.avg_loss, 4),
            "profit_factor": round(self.profit_factor, 4) if self.profit_factor else None,
            "expectancy": round(self.expectancy, 4),
            "max_drawdown": round(self.max_drawdown, 4),
            "avg_rr": round(self.avg_rr, 4),
            # Net
            "avg_net_pnl": round(self.avg_net_pnl, 4),
            "net_profit_factor": round(self.net_profit_factor, 4) if self.net_profit_factor else None,
            "net_expectancy": round(self.net_expectancy, 4),
            "total_costs_pct": round(self.total_costs_pct, 4),
            "avg_costs_per_trade": round(self.avg_costs_per_trade, 4),
            # Breakdowns
            "by_timeframe": {k: v.to_dict() for k, v in self.by_timeframe.items()},
            "by_regime": {k: v.to_dict() for k, v in self.by_regime.items()},
            "by_symbol_group": {k: v.to_dict() for k, v in self.by_symbol_group.items()},
            "by_exchange": {k: v.to_dict() for k, v in self.by_exchange.items()},
            "by_direction": {k: v.to_dict() for k, v in self.by_direction.items()},
        }

    def summary(self) -> str:
        """Краткое текстовое резюме."""
        return (
            f"Trades: {self.total_trades} (W:{self.winning_trades} L:{self.losing_trades})\n"
            f"Win Rate: {self.winrate:.1%}\n"
            f"Gross PF: {self.profit_factor:.2f if self.profit_factor else 'N/A'} | "
            f"Net PF: {self.net_profit_factor:.2f if self.net_profit_factor else 'N/A'}\n"
            f"Gross Exp: {self.expectancy:.2f}% | Net Exp: {self.net_expectancy:.2f}%\n"
            f"Max DD: {self.max_drawdown:.2f}%\n"
            f"Avg Costs/Trade: {self.avg_costs_per_trade:.3f}%"
        )


class Backtester:
    """Бэктестер торговых сигналов с моделью издержек."""

    def __init__(
        self,
        k_sl: float | None = None,
        k_tp: float | None = None,
        cost_model: CostModel | None = None,
    ) -> None:
        settings = get_settings()
        self.k_sl = k_sl or settings.k_sl
        self.k_tp = k_tp or settings.k_tp
        self.cost_model = cost_model or CostModel.from_settings()

    def run(
        self,
        df: pd.DataFrame,
        predictions: pd.Series,
        timeframe: str,
        confidence: pd.Series | None = None,
        confidence_threshold: float = 0.6,
        symbol: str | None = None,
        exchange: str | None = None,
        regime_trend: pd.Series | None = None,
        regime_volatility: pd.Series | None = None,
        symbol_group: int | None = None,
    ) -> BacktestResult:
        """
        Запустить бэктест.

        Args:
            df: DataFrame с OHLCV данными
            predictions: Series с предсказаниями (0=HOLD, 1=BUY, 2=SELL)
            timeframe: таймфрейм
            confidence: Series с confidence scores
            confidence_threshold: порог confidence
            symbol: торговая пара (для breakdown)
            exchange: биржа (для breakdown)
            regime_trend: Series с режимом тренда (для breakdown)
            regime_volatility: Series с режимом волатильности (для breakdown)
            symbol_group: группа символа (для breakdown)

        Returns:
            BacktestResult с gross и net метриками
        """
        if len(df) != len(predictions):
            raise ValueError("df and predictions must have same length")

        horizon = TimeframeConfig.get_horizon(timeframe)

        # Рассчитываем ATR
        atr = calculate_atr(df["high"], df["low"], df["close"])

        # Минуты в одной свече для расчёта holding time
        tf_minutes = self._get_timeframe_minutes(timeframe)

        trades: list[Trade] = []
        equity_curve_gross = [1.0]  # Gross equity
        equity_curve_net = [1.0]    # Net equity (с издержками)

        backtest_start = None
        backtest_end = None

        for i in range(len(df) - horizon):
            pred = predictions.iloc[i]

            # Пропускаем HOLD
            if pred == Label.HOLD:
                continue

            # Проверяем confidence
            if confidence is not None and confidence.iloc[i] < confidence_threshold:
                continue

            entry_price = df["close"].iloc[i]
            current_atr = atr.iloc[i]

            if pd.isna(current_atr) or current_atr == 0:
                continue

            # Рассчитываем уровни
            if pred == Label.BUY:
                direction = SignalDirection.BUY
                stop_loss = entry_price - current_atr * self.k_sl
                take_profit = entry_price + current_atr * self.k_tp
            else:  # SELL
                direction = SignalDirection.SELL
                stop_loss = entry_price + current_atr * self.k_sl
                take_profit = entry_price - current_atr * self.k_tp

            # Контекст для breakdown
            ctx_regime_trend = regime_trend.iloc[i] if regime_trend is not None else None
            ctx_regime_vol = regime_volatility.iloc[i] if regime_volatility is not None else None

            # Симулируем сделку
            trade = self._simulate_trade(
                df=df,
                idx=i,
                horizon=horizon,
                direction=direction,
                entry_price=entry_price,
                stop_loss=stop_loss,
                take_profit=take_profit,
                tf_minutes=tf_minutes,
                symbol=symbol,
                timeframe=timeframe,
                exchange=exchange,
                regime_trend=int(ctx_regime_trend) if ctx_regime_trend is not None else None,
                regime_volatility=int(ctx_regime_vol) if ctx_regime_vol is not None else None,
                symbol_group=symbol_group,
            )

            trades.append(trade)

            # Обновляем equity curves
            if trade.pnl_pct is not None:
                equity_curve_gross.append(equity_curve_gross[-1] * (1 + trade.pnl_pct / 100))
            if trade.net_pnl_pct is not None:
                equity_curve_net.append(equity_curve_net[-1] * (1 + trade.net_pnl_pct / 100))

            # Track backtest period
            if trade.entry_time:
                if backtest_start is None:
                    backtest_start = trade.entry_time
                backtest_end = trade.entry_time

        # Рассчитываем метрики
        result = self._calculate_results(trades, equity_curve_gross, equity_curve_net)
        result.cost_model = self.cost_model
        result.backtest_start = backtest_start
        result.backtest_end = backtest_end

        return result

    def _get_timeframe_minutes(self, timeframe: str) -> int:
        """Получить количество минут в таймфрейме."""
        tf_map = {
            "1m": 1,
            "5m": 5,
            "15m": 15,
            "30m": 30,
            "1h": 60,
            "4h": 240,
            "1d": 1440,
        }
        return tf_map.get(timeframe, 60)

    def _simulate_trade(
        self,
        df: pd.DataFrame,
        idx: int,
        horizon: int,
        direction: SignalDirection,
        entry_price: float,
        stop_loss: float,
        take_profit: float,
        tf_minutes: int,
        symbol: str | None = None,
        timeframe: str | None = None,
        exchange: str | None = None,
        regime_trend: int | None = None,
        regime_volatility: int | None = None,
        symbol_group: int | None = None,
    ) -> Trade:
        """Симулировать одну сделку с учётом издержек."""
        entry_time = df["timestamp"].iloc[idx] if "timestamp" in df else None

        for j in range(1, min(horizon + 1, len(df) - idx)):
            high = df["high"].iloc[idx + j]
            low = df["low"].iloc[idx + j]
            exit_time = df["timestamp"].iloc[idx + j] if "timestamp" in df else None

            # Время удержания в часах
            holding_hours = (j * tf_minutes) / 60.0

            if direction == SignalDirection.BUY:
                # Проверяем SL
                if low <= stop_loss:
                    pnl_pct = (stop_loss - entry_price) / entry_price * 100
                    costs_pct, net_pnl = self._apply_costs(pnl_pct, holding_hours)
                    return Trade(
                        entry_time=entry_time,
                        exit_time=exit_time,
                        direction=direction,
                        entry_price=entry_price,
                        exit_price=stop_loss,
                        stop_loss=stop_loss,
                        take_profit=take_profit,
                        pnl_pct=pnl_pct,
                        outcome="sl",
                        costs_pct=costs_pct,
                        net_pnl_pct=net_pnl,
                        symbol=symbol,
                        timeframe=timeframe,
                        exchange=exchange,
                        regime_trend=regime_trend,
                        regime_volatility=regime_volatility,
                        symbol_group=symbol_group,
                        holding_hours=holding_hours,
                    )
                # Проверяем TP
                if high >= take_profit:
                    pnl_pct = (take_profit - entry_price) / entry_price * 100
                    costs_pct, net_pnl = self._apply_costs(pnl_pct, holding_hours)
                    return Trade(
                        entry_time=entry_time,
                        exit_time=exit_time,
                        direction=direction,
                        entry_price=entry_price,
                        exit_price=take_profit,
                        stop_loss=stop_loss,
                        take_profit=take_profit,
                        pnl_pct=pnl_pct,
                        outcome="tp",
                        costs_pct=costs_pct,
                        net_pnl_pct=net_pnl,
                        symbol=symbol,
                        timeframe=timeframe,
                        exchange=exchange,
                        regime_trend=regime_trend,
                        regime_volatility=regime_volatility,
                        symbol_group=symbol_group,
                        holding_hours=holding_hours,
                    )
            else:  # SELL
                # Проверяем SL
                if high >= stop_loss:
                    pnl_pct = (entry_price - stop_loss) / entry_price * 100
                    costs_pct, net_pnl = self._apply_costs(pnl_pct, holding_hours)
                    return Trade(
                        entry_time=entry_time,
                        exit_time=exit_time,
                        direction=direction,
                        entry_price=entry_price,
                        exit_price=stop_loss,
                        stop_loss=stop_loss,
                        take_profit=take_profit,
                        pnl_pct=pnl_pct,
                        outcome="sl",
                        costs_pct=costs_pct,
                        net_pnl_pct=net_pnl,
                        symbol=symbol,
                        timeframe=timeframe,
                        exchange=exchange,
                        regime_trend=regime_trend,
                        regime_volatility=regime_volatility,
                        symbol_group=symbol_group,
                        holding_hours=holding_hours,
                    )
                # Проверяем TP
                if low <= take_profit:
                    pnl_pct = (entry_price - take_profit) / entry_price * 100
                    costs_pct, net_pnl = self._apply_costs(pnl_pct, holding_hours)
                    return Trade(
                        entry_time=entry_time,
                        exit_time=exit_time,
                        direction=direction,
                        entry_price=entry_price,
                        exit_price=take_profit,
                        stop_loss=stop_loss,
                        take_profit=take_profit,
                        pnl_pct=pnl_pct,
                        outcome="tp",
                        costs_pct=costs_pct,
                        net_pnl_pct=net_pnl,
                        symbol=symbol,
                        timeframe=timeframe,
                        exchange=exchange,
                        regime_trend=regime_trend,
                        regime_volatility=regime_volatility,
                        symbol_group=symbol_group,
                        holding_hours=holding_hours,
                    )

        # Не достигли ни TP, ни SL
        return Trade(
            entry_time=entry_time,
            exit_time=None,
            direction=direction,
            entry_price=entry_price,
            exit_price=None,
            stop_loss=stop_loss,
            take_profit=take_profit,
            pnl_pct=None,
            outcome="open",
            costs_pct=0.0,
            net_pnl_pct=None,
            symbol=symbol,
            timeframe=timeframe,
            exchange=exchange,
            regime_trend=regime_trend,
            regime_volatility=regime_volatility,
            symbol_group=symbol_group,
            holding_hours=(horizon * tf_minutes) / 60.0,
        )

    def _apply_costs(self, gross_pnl_pct: float, holding_hours: float) -> tuple[float, float]:
        """
        Применить издержки к gross P&L.
        
        Returns:
            (total_costs_pct, net_pnl_pct)
        """
        # Round-trip costs (entry + exit)
        round_trip = self.cost_model.total_round_trip_pct()

        # Funding cost
        funding = self.cost_model.funding_cost_pct(holding_hours)

        total_costs = round_trip + funding
        net_pnl = gross_pnl_pct - total_costs

        return total_costs, net_pnl

    def _calculate_results(
        self,
        trades: list[Trade],
        equity_curve_gross: list[float],
        equity_curve_net: list[float],
    ) -> BacktestResult:
        """Рассчитать итоговые метрики с gross и net."""
        if not trades:
            return BacktestResult(
                total_trades=0,
                winning_trades=0,
                losing_trades=0,
                hold_trades=0,
                winrate=0.0,
                avg_pnl=0.0,
                avg_win=0.0,
                avg_loss=0.0,
                profit_factor=None,
                expectancy=0.0,
                max_drawdown=0.0,
                avg_rr=0.0,
                trades=[],
            )

        # Фильтруем закрытые сделки
        closed_trades = [t for t in trades if t.pnl_pct is not None]

        if not closed_trades:
            return BacktestResult(
                total_trades=len(trades),
                winning_trades=0,
                losing_trades=0,
                hold_trades=len([t for t in trades if t.outcome == "open"]),
                winrate=0.0,
                avg_pnl=0.0,
                avg_win=0.0,
                avg_loss=0.0,
                profit_factor=None,
                expectancy=0.0,
                max_drawdown=0.0,
                avg_rr=0.0,
                trades=trades,
            )

        wins = [t for t in closed_trades if t.outcome == "tp"]
        losses = [t for t in closed_trades if t.outcome == "sl"]

        winning_trades = len(wins)
        losing_trades = len(losses)
        total_closed = winning_trades + losing_trades

        winrate = winning_trades / total_closed if total_closed > 0 else 0.0

        # Gross metrics
        gross_pnls = [t.pnl_pct for t in closed_trades]
        avg_pnl = float(np.mean(gross_pnls)) if gross_pnls else 0.0

        win_pnls = [t.pnl_pct for t in wins]
        loss_pnls = [t.pnl_pct for t in losses]

        avg_win = float(np.mean(win_pnls)) if win_pnls else 0.0
        avg_loss = float(np.mean(loss_pnls)) if loss_pnls else 0.0

        # Gross profit factor
        gross_profit = sum(p for p in win_pnls) if win_pnls else 0
        gross_loss_sum = abs(sum(p for p in loss_pnls)) if loss_pnls else 0
        profit_factor = gross_profit / gross_loss_sum if gross_loss_sum > 0 else None

        # Gross expectancy
        expectancy = avg_pnl

        # Net metrics
        net_pnls = [t.net_pnl_pct for t in closed_trades if t.net_pnl_pct is not None]
        avg_net_pnl = float(np.mean(net_pnls)) if net_pnls else 0.0

        # Net profit factor
        net_wins = [t.net_pnl_pct for t in wins if t.net_pnl_pct is not None and t.net_pnl_pct > 0]
        net_losses = [t.net_pnl_pct for t in closed_trades if t.net_pnl_pct is not None and t.net_pnl_pct < 0]
        net_profit = sum(net_wins) if net_wins else 0
        net_loss_sum = abs(sum(net_losses)) if net_losses else 0
        net_profit_factor = net_profit / net_loss_sum if net_loss_sum > 0 else None

        # Net expectancy
        net_expectancy = avg_net_pnl

        # Total costs
        costs = [t.costs_pct for t in closed_trades]
        total_costs_pct = sum(costs) if costs else 0.0
        avg_costs_per_trade = float(np.mean(costs)) if costs else 0.0

        # Max drawdown (на net equity)
        equity = np.array(equity_curve_net)
        running_max = np.maximum.accumulate(equity)
        drawdowns = (running_max - equity) / running_max * 100
        max_drawdown = float(np.max(drawdowns)) if len(drawdowns) > 0 else 0.0

        # Average R:R (realized)
        avg_rr = abs(avg_win / avg_loss) if avg_loss != 0 else 0.0

        # Breakdowns
        by_timeframe = self._calculate_breakdown(closed_trades, "timeframe")
        by_regime = self._calculate_breakdown_regime(closed_trades)
        by_symbol_group = self._calculate_breakdown(closed_trades, "symbol_group")
        by_exchange = self._calculate_breakdown(closed_trades, "exchange")
        by_direction = self._calculate_breakdown_direction(closed_trades)

        return BacktestResult(
            total_trades=len(trades),
            winning_trades=winning_trades,
            losing_trades=losing_trades,
            hold_trades=len([t for t in trades if t.outcome == "open"]),
            winrate=winrate,
            avg_pnl=avg_pnl,
            avg_win=avg_win,
            avg_loss=avg_loss,
            profit_factor=profit_factor,
            expectancy=expectancy,
            max_drawdown=max_drawdown,
            avg_rr=avg_rr,
            avg_net_pnl=avg_net_pnl,
            net_profit_factor=net_profit_factor,
            net_expectancy=net_expectancy,
            total_costs_pct=total_costs_pct,
            avg_costs_per_trade=avg_costs_per_trade,
            trades=trades,
            by_timeframe=by_timeframe,
            by_regime=by_regime,
            by_symbol_group=by_symbol_group,
            by_exchange=by_exchange,
            by_direction=by_direction,
        )

    def _calculate_breakdown(
        self,
        trades: list[Trade],
        key: str,
    ) -> dict[str, BreakdownStats]:
        """Рассчитать breakdown по заданному ключу."""
        groups: dict[str, list[Trade]] = defaultdict(list)

        for t in trades:
            val = getattr(t, key, None)
            if val is not None:
                groups[str(val)].append(t)

        result = {}
        for group_key, group_trades in groups.items():
            result[group_key] = self._calc_breakdown_stats(group_trades)

        return result

    def _calculate_breakdown_regime(self, trades: list[Trade]) -> dict[str, BreakdownStats]:
        """Рассчитать breakdown по комбинации trend + volatility."""
        groups: dict[str, list[Trade]] = defaultdict(list)

        for t in trades:
            if t.regime_trend is not None and t.regime_volatility is not None:
                # Readable names
                trend_name = {1: "UP", -1: "DOWN", 0: "RANGE"}.get(t.regime_trend, "UNKNOWN")
                vol_name = {1: "HIGH", -1: "LOW", 0: "NORMAL"}.get(t.regime_volatility, "UNKNOWN")
                key = f"{trend_name}_{vol_name}"
                groups[key].append(t)

        result = {}
        for group_key, group_trades in groups.items():
            result[group_key] = self._calc_breakdown_stats(group_trades)

        return result

    def _calculate_breakdown_direction(self, trades: list[Trade]) -> dict[str, BreakdownStats]:
        """Рассчитать breakdown по направлению."""
        groups: dict[str, list[Trade]] = defaultdict(list)

        for t in trades:
            key = t.direction.value
            groups[key].append(t)

        result = {}
        for group_key, group_trades in groups.items():
            result[group_key] = self._calc_breakdown_stats(group_trades)

        return result

    def _calc_breakdown_stats(self, trades: list[Trade]) -> BreakdownStats:
        """Рассчитать статистику для группы сделок."""
        if not trades:
            return BreakdownStats()

        wins = [t for t in trades if t.outcome == "tp"]
        losses = [t for t in trades if t.outcome == "sl"]

        count = len(trades)
        win_count = len(wins)
        loss_count = len(losses)
        winrate = win_count / count if count > 0 else 0.0

        gross_pnls = [t.pnl_pct for t in trades if t.pnl_pct is not None]
        net_pnls = [t.net_pnl_pct for t in trades if t.net_pnl_pct is not None]
        costs = [t.costs_pct for t in trades]

        gross_pnl = sum(gross_pnls) if gross_pnls else 0.0
        net_pnl = sum(net_pnls) if net_pnls else 0.0
        total_costs = sum(costs) if costs else 0.0

        avg_gross = float(np.mean(gross_pnls)) if gross_pnls else 0.0
        avg_net = float(np.mean(net_pnls)) if net_pnls else 0.0

        # Profit factor (net)
        net_wins = [p for p in net_pnls if p > 0]
        net_losses = [p for p in net_pnls if p < 0]
        net_profit = sum(net_wins) if net_wins else 0.0
        net_loss_sum = abs(sum(net_losses)) if net_losses else 0.0
        pf = net_profit / net_loss_sum if net_loss_sum > 0 else None

        return BreakdownStats(
            count=count,
            wins=win_count,
            losses=loss_count,
            winrate=winrate,
            gross_pnl=gross_pnl,
            net_pnl=net_pnl,
            total_costs=total_costs,
            avg_gross_pnl=avg_gross,
            avg_net_pnl=avg_net,
            profit_factor=pf,
            expectancy=avg_net,
        )

