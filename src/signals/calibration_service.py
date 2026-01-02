"""
Сервис автоматической калибровки модели на основе реальных результатов.

Связывает:
- OutcomeTracker (собирает результаты сигналов)
- DecisionLogger (анализирует ошибки и win rate)
- AdaptiveThreshold (подстраивает пороги)

Сохраняет историю калибровок для анализа и отладки.
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from src.config import (
    RegimeTrend,
    RegimeVolatility,
    SymbolGroup,
    get_logger,
    get_settings,
)
from src.storage import SignalRepository, get_async_session
from src.storage.retry import retry_db_operation
from src.strategy.ml_engine.decision_logger import get_decision_logger
from src.strategy.ml_engine.threshold_manager import get_threshold_manager

logger = get_logger(__name__)


class CalibrationService:
    """
    Сервис автоматической калибровки порогов на основе реальных результатов.
    
    Логика:
    1. Получает сигналы с outcomes из БД
    2. Группирует по контекстам (symbol_group, regime, timeframe)
    3. Вычисляет win rate для каждого контекста
    4. Обновляет пороги в AdaptiveThreshold:
       - Если win rate высокий (>60%) → снижает порог
       - Если win rate низкий (<50%) → повышает порог
    5. Сохраняет историю калибровок для анализа
    """

    def __init__(self) -> None:
        self.threshold_manager = get_threshold_manager()
        self.decision_logger = get_decision_logger()
        self.settings = get_settings()
        self._history_path = Path(self.settings.calibration_history_path)

    @retry_db_operation()
    async def calibrate_thresholds(
        self,
        lookback_days: int = 7,
        min_samples_per_context: int = 10,
    ) -> dict[str, Any]:
        """
        Откалибровать пороги на основе недавних результатов.
        
        Args:
            lookback_days: сколько дней истории учитывать
            min_samples_per_context: минимум сэмплов для обновления порога
            
        Returns:
            Статистика калибровки
        """
        cutoff_date = (datetime.now(UTC) - timedelta(days=lookback_days)).replace(tzinfo=None)

        # Собираем статистику по контекстам
        context_stats = await self._collect_context_stats(cutoff_date)

        if not context_stats:
            logger.info("No outcomes available for calibration")
            return {"updated": 0, "insufficient_data": 0}

        stats = {
            "updated": 0,
            "insufficient_data": 0,
            "contexts_analyzed": len(context_stats),
            "adjustments": [],
        }

        # Обновляем пороги для каждого контекста
        for context_key, data in context_stats.items():
            if data["sample_size"] < min_samples_per_context:
                stats["insufficient_data"] += 1
                continue

            # Парсим контекст
            parts = context_key.split("_")
            symbol_group = int(parts[0])
            regime_trend = int(parts[1])
            regime_volatility = int(parts[2])
            timeframe = parts[3]

            win_rate = data["win_rate"]
            sample_size = data["sample_size"]

            # Конвертируем int в enum для threshold_manager
            trend_map = {1: RegimeTrend.UP, -1: RegimeTrend.DOWN, 0: RegimeTrend.RANGE}
            vol_map = {1: RegimeVolatility.HIGH, -1: RegimeVolatility.LOW, 0: RegimeVolatility.NORMAL}

            trend = trend_map.get(regime_trend, RegimeTrend.RANGE)
            vol = vol_map.get(regime_volatility, RegimeVolatility.NORMAL)

            # Получаем текущий порог
            old_threshold = self.threshold_manager.get_threshold(
                symbol_group=symbol_group,
                regime_trend=trend,
                regime_volatility=vol,
                timeframe=timeframe,
            )

            # Обновляем базовый порог в AdaptiveThreshold
            self.threshold_manager.update_from_performance(
                symbol_group=symbol_group,
                regime_trend=trend.value,
                regime_volatility=vol.value,
                timeframe=timeframe,
                win_rate=win_rate,
                sample_size=sample_size,
            )

            # Получаем новый порог
            new_threshold = self.threshold_manager.get_threshold(
                symbol_group=symbol_group,
                regime_trend=trend,
                regime_volatility=vol,
                timeframe=timeframe,
            )

            if abs(new_threshold - old_threshold) > 0.001:
                adjustment = {
                    "context": context_key,
                    "old_threshold": round(old_threshold, 3),
                    "new_threshold": round(new_threshold, 3),
                    "win_rate": round(win_rate, 3),
                    "sample_size": sample_size,
                }
                stats["adjustments"].append(adjustment)
                stats["updated"] += 1

                logger.info(
                    f"Calibrated {context_key}: threshold {old_threshold:.3f} → {new_threshold:.3f} "
                    f"(WR={win_rate:.1%}, n={sample_size})"
                )

        logger.info(
            f"Calibration complete: updated={stats['updated']}, "
            f"insufficient_data={stats['insufficient_data']}, "
            f"contexts={stats['contexts_analyzed']}"
        )

        # Сохраняем историю калибровки
        if stats["updated"] > 0:
            self._save_calibration_history(stats)
            # Threshold manager уже сохраняет после update_from_performance с auto_save=True

        return stats

    def _save_calibration_history(self, stats: dict[str, Any]) -> None:
        """Сохранить историю калибровки для анализа."""
        try:
            self._history_path.parent.mkdir(parents=True, exist_ok=True)

            # Загружаем существующую историю
            history: list[dict[str, Any]] = []
            if self._history_path.exists():
                try:
                    with open(self._history_path, encoding="utf-8") as f:
                        history = json.load(f)
                except (json.JSONDecodeError, Exception):
                    history = []

            # Добавляем новую запись
            entry = {
                "timestamp": datetime.now(UTC).isoformat(),
                "updated": stats["updated"],
                "insufficient_data": stats["insufficient_data"],
                "contexts_analyzed": stats["contexts_analyzed"],
                "adjustments": stats.get("adjustments", []),
                "threshold_config_version": self.threshold_manager.config.version,
                "calibration_count": self.threshold_manager.config.calibration_count,
            }
            history.append(entry)

            # Ограничиваем историю последними 1000 записями
            history = history[-1000:]

            with open(self._history_path, "w", encoding="utf-8") as f:
                json.dump(history, f, indent=2, ensure_ascii=False)

            logger.debug(f"Calibration history saved to {self._history_path}")
        except Exception as e:
            logger.warning(f"Failed to save calibration history: {e}")

    async def _collect_context_stats(
        self,
        cutoff_date: datetime,
    ) -> dict[str, dict[str, Any]]:
        """
        Собрать статистику по контекстам из БД.
        
        Returns:
            {
                "context_key": {
                    "sample_size": int,
                    "win_rate": float,
                    "avg_pnl": float,
                }
            }
        """
        context_stats = defaultdict(lambda: {
            "tp_count": 0,
            "sl_count": 0,
            "expired_count": 0,
            "total_pnl": 0.0,
        })

        async with get_async_session() as session:
            repo = SignalRepository(session)

            # Получаем все сигналы с outcomes после cutoff_date
            signals = await repo.get_signals_history(
                start=cutoff_date,
                limit=10000,  # берём большой лимит
            )

            for signal in signals:
                # Пропускаем сигналы без outcome
                if not signal.outcome:
                    continue

                # Определяем symbol_group
                base = signal.symbol.split("/")[0].upper()
                if "BTC" in base:
                    symbol_group = SymbolGroup.BTC
                elif "ETH" in base:
                    symbol_group = SymbolGroup.ETH
                else:
                    from src.config import MAJOR_ALTS
                    if base in MAJOR_ALTS:
                        symbol_group = SymbolGroup.MAJOR_ALT
                    else:
                        symbol_group = SymbolGroup.ALT

                # Конвертируем regime в int
                trend_map = {"UP": 1, "DOWN": -1, "RANGE": 0}
                vol_map = {"HIGH": 1, "LOW": -1, "NORMAL": 0}

                regime_trend = trend_map.get(signal.regime_trend.value, 0)
                regime_volatility = vol_map.get(signal.regime_volatility.value, 0)

                # Создаём context key
                context_key = f"{symbol_group}_{regime_trend}_{regime_volatility}_{signal.timeframe}"

                # Обновляем статистику
                stats = context_stats[context_key]

                if signal.outcome == "tp":
                    stats["tp_count"] += 1
                elif signal.outcome == "sl":
                    stats["sl_count"] += 1
                else:  # expired
                    stats["expired_count"] += 1

                if signal.actual_pnl_pct is not None:
                    stats["total_pnl"] += signal.actual_pnl_pct

        # Вычисляем итоговые метрики
        result = {}
        for context_key, stats in context_stats.items():
            total = stats["tp_count"] + stats["sl_count"] + stats["expired_count"]
            if total == 0:
                continue

            # Win rate = (TP + небольшая часть expired) / total
            # Считаем что expired не убыток, но и не полный профит
            win_rate = (stats["tp_count"] + stats["expired_count"] * 0.1) / total
            avg_pnl = stats["total_pnl"] / total if total > 0 else 0.0

            result[context_key] = {
                "sample_size": total,
                "win_rate": win_rate,
                "avg_pnl": avg_pnl,
                "tp_count": stats["tp_count"],
                "sl_count": stats["sl_count"],
                "expired_count": stats["expired_count"],
            }

        return result

    async def get_calibration_report(self) -> dict[str, Any]:
        """
        Получить отчёт о текущей калибровке.
        
        Returns:
            Статистика по всем контекстам и текущим порогам
        """
        cutoff_date = (datetime.now(UTC) - timedelta(days=7)).replace(tzinfo=None)
        context_stats = await self._collect_context_stats(cutoff_date)

        report = {
            "total_contexts": len(context_stats),
            "total_samples": sum(s["sample_size"] for s in context_stats.values()),
            "contexts": [],
        }

        # Сортируем по количеству сэмплов
        sorted_contexts = sorted(
            context_stats.items(),
            key=lambda x: x[1]["sample_size"],
            reverse=True,
        )

        for context_key, stats in sorted_contexts[:20]:  # топ-20
            parts = context_key.split("_")
            symbol_group = int(parts[0])
            regime_trend = int(parts[1])
            regime_volatility = int(parts[2])
            timeframe = parts[3]

            trend_map = {1: RegimeTrend.UP, -1: RegimeTrend.DOWN, 0: RegimeTrend.RANGE}
            vol_map = {1: RegimeVolatility.HIGH, -1: RegimeVolatility.LOW, 0: RegimeVolatility.NORMAL}

            current_threshold = self.threshold_manager.get_threshold(
                symbol_group=symbol_group,
                regime_trend=trend_map.get(regime_trend, RegimeTrend.RANGE),
                regime_volatility=vol_map.get(regime_volatility, RegimeVolatility.NORMAL),
                timeframe=timeframe,
            )

            report["contexts"].append({
                "context": context_key,
                "sample_size": stats["sample_size"],
                "win_rate": round(stats["win_rate"], 3),
                "avg_pnl": round(stats["avg_pnl"], 2),
                "tp": stats["tp_count"],
                "sl": stats["sl_count"],
                "expired": stats["expired_count"],
                "current_threshold": round(current_threshold, 3),
            })

        return report

    def get_calibration_history(self, limit: int = 50) -> list[dict[str, Any]]:
        """
        Получить историю калибровок.
        
        Args:
            limit: максимальное количество записей
            
        Returns:
            Список записей калибровок (от новых к старым)
        """
        if not self._history_path.exists():
            return []

        try:
            with open(self._history_path, encoding="utf-8") as f:
                history = json.load(f)
            return history[-limit:][::-1]  # Новые сначала
        except Exception as e:
            logger.warning(f"Failed to load calibration history: {e}")
            return []

    def get_threshold_config_status(self) -> dict[str, Any]:
        """
        Получить текущий статус конфигурации порогов.
        
        Returns:
            Информация о текущей конфигурации и последних калибровках
        """
        config = self.threshold_manager.config
        recent_history = self.get_calibration_history(limit=5)

        return {
            "version": config.version,
            "last_updated": config.last_updated,
            "calibration_count": config.calibration_count,
            "base_thresholds": {
                "BTC": config.base_by_symbol_group.get(SymbolGroup.BTC, 0.47),
                "ETH": config.base_by_symbol_group.get(SymbolGroup.ETH, 0.49),
                "MAJOR_ALT": config.base_by_symbol_group.get(SymbolGroup.MAJOR_ALT, 0.52),
                "ALT": config.base_by_symbol_group.get(SymbolGroup.ALT, 0.56),
            },
            "recent_calibrations": [
                {
                    "timestamp": h["timestamp"],
                    "updated": h["updated"],
                    "contexts_analyzed": h["contexts_analyzed"],
                }
                for h in recent_history
            ],
        }


# Singleton instance
_calibration_service: CalibrationService | None = None


def get_calibration_service() -> CalibrationService:
    """Получить singleton сервиса калибровки."""
    global _calibration_service
    if _calibration_service is None:
        _calibration_service = CalibrationService()
    return _calibration_service



