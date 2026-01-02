"""
Адаптивное управление порогами confidence.

Threshold зависит от:
- символа (BTC/ETH/ALT)
- режима рынка (trend/range, high/low vol)
- таймфрейма

Поддерживает персистентность: сохранение/загрузка конфигурации из JSON.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.config import (
    RegimeTrend,
    RegimeVolatility,
    SymbolGroup,
    get_logger,
    get_settings,
)

logger = get_logger(__name__)


@dataclass
class ThresholdConfig:
    """Конфигурация порогов для разных контекстов."""

    # Базовые пороги по группам символов
    # Снижены до реалистичных значений на основе диагностики модели (avg confidence ~0.45-0.47)
    # Калибровка через outcome tracking будет подстраивать эти значения автоматически
    base_by_symbol_group: dict[int, float] = field(default_factory=lambda: {
        SymbolGroup.BTC: 0.47,      # BTC более предсказуем (было 0.50)
        SymbolGroup.ETH: 0.49,      # ETH немного сложнее (было 0.53)
        SymbolGroup.MAJOR_ALT: 0.52,  # Major alts (было 0.56)
        SymbolGroup.ALT: 0.56,      # Alts (было 0.60)
    })

    # Корректировки по режиму тренда
    trend_adjustment: dict[str, float] = field(default_factory=lambda: {
        "UP": -0.03,    # В тренде можно быть менее строгим
        "DOWN": -0.03,
        "RANGE": 0.05,  # В боковике — строже
    })

    # Корректировки по волатильности
    volatility_adjustment: dict[str, float] = field(default_factory=lambda: {
        "HIGH": 0.05,   # Высокая волатильность — осторожнее
        "NORMAL": 0.0,
        "LOW": -0.02,   # Низкая волатильность — можно рискнуть
    })

    # Корректировки по таймфрейму
    timeframe_adjustment: dict[str, float] = field(default_factory=lambda: {
        "1m": 0.08,     # Маленькие TF — больше шума
        "5m": 0.05,
        "15m": 0.02,
        "1h": 0.0,      # Базовый
        "4h": -0.02,
        "1d": -0.03,    # Большие TF — меньше шума
    })

    # Границы (снижены для соответствия реальным вероятностям модели)
    min_threshold: float = 0.40
    max_threshold: float = 0.75

    # Метаданные для версионирования
    version: str = "1.0.0"
    last_updated: str | None = None
    calibration_count: int = 0


class AdaptiveThresholdManager:
    """Менеджер адаптивных порогов confidence с персистентностью."""

    def __init__(
        self,
        config: ThresholdConfig | None = None,
        auto_load: bool = True,
    ) -> None:
        self.settings = get_settings()
        self._cache: dict[str, float] = {}
        self._config_path = Path(self.settings.threshold_config_path)

        # Загружаем из файла если auto_load и файл существует
        if auto_load and self._config_path.exists():
            loaded_config = self._load_from_file()
            self.config = loaded_config if loaded_config else (config or ThresholdConfig())
            if loaded_config:
                logger.info(
                    f"Loaded threshold config v{self.config.version} "
                    f"(calibrations: {self.config.calibration_count}, "
                    f"last: {self.config.last_updated})"
                )
        else:
            self.config = config or ThresholdConfig()
            if auto_load:
                logger.info("No threshold config found, using defaults")

    def get_threshold(
        self,
        symbol_group: int,
        regime_trend: RegimeTrend | str,
        regime_volatility: RegimeVolatility | str,
        timeframe: str,
    ) -> float:
        """
        Получить порог confidence для текущего контекста.
        
        Args:
            symbol_group: группа символа (0=BTC, 1=ETH, 2=MAJOR_ALT, 3=ALT)
            regime_trend: текущий тренд (UP/DOWN/RANGE)
            regime_volatility: текущая волатильность (HIGH/NORMAL/LOW)
            timeframe: таймфрейм (1m, 5m, 15m, 1h, 4h, 1d)
            
        Returns:
            float: порог confidence [0.45, 0.85]
        """
        # Нормализуем входные данные
        trend_str = regime_trend.value if hasattr(regime_trend, 'value') else str(regime_trend)
        vol_str = regime_volatility.value if hasattr(regime_volatility, 'value') else str(regime_volatility)

        # Создаём ключ для кэша
        cache_key = f"{symbol_group}_{trend_str}_{vol_str}_{timeframe}"

        if cache_key in self._cache:
            return self._cache[cache_key]

        # Базовый порог по группе символа
        base = self.config.base_by_symbol_group.get(
            symbol_group,
            self.settings.default_confidence_threshold
        )

        # Применяем корректировки
        trend_adj = self.config.trend_adjustment.get(trend_str, 0.0)
        vol_adj = self.config.volatility_adjustment.get(vol_str, 0.0)
        tf_adj = self.config.timeframe_adjustment.get(timeframe, 0.0)

        # Итоговый порог
        threshold = base + trend_adj + vol_adj + tf_adj

        # Ограничиваем границами
        threshold = max(self.config.min_threshold, min(self.config.max_threshold, threshold))

        # Кэшируем
        self._cache[cache_key] = threshold

        logger.debug(
            f"Threshold for {cache_key}: base={base:.2f}, "
            f"trend={trend_adj:+.2f}, vol={vol_adj:+.2f}, tf={tf_adj:+.2f} → {threshold:.2f}"
        )

        return threshold

    def get_threshold_for_context(
        self,
        symbol: str,
        regime_trend: int,
        regime_volatility: int,
        timeframe: str,
    ) -> float:
        """
        Получить порог по raw значениям из фич.
        
        Args:
            symbol: торговая пара
            regime_trend: 1=UP, -1=DOWN, 0=RANGE
            regime_volatility: 1=HIGH, -1=LOW, 0=NORMAL
            timeframe: таймфрейм
            
        Returns:
            float: порог confidence
        """
        from src.config import MAJOR_ALTS

        # Определяем группу символа
        base = symbol.split("/")[0].upper() if "/" in symbol else symbol.upper()
        if "BTC" in base:
            symbol_group = SymbolGroup.BTC
        elif "ETH" in base:
            symbol_group = SymbolGroup.ETH
        elif base in MAJOR_ALTS:
            symbol_group = SymbolGroup.MAJOR_ALT
        else:
            symbol_group = SymbolGroup.ALT

        # Конвертируем regime значения
        trend_map = {1: RegimeTrend.UP, -1: RegimeTrend.DOWN, 0: RegimeTrend.RANGE}
        vol_map = {1: RegimeVolatility.HIGH, -1: RegimeVolatility.LOW, 0: RegimeVolatility.NORMAL}

        return self.get_threshold(
            symbol_group=symbol_group,
            regime_trend=trend_map.get(regime_trend, RegimeTrend.RANGE),
            regime_volatility=vol_map.get(regime_volatility, RegimeVolatility.NORMAL),
            timeframe=timeframe,
        )

    def update_from_performance(
        self,
        symbol_group: int,
        regime_trend: str,
        regime_volatility: str,
        timeframe: str,
        win_rate: float,
        sample_size: int,
        auto_save: bool = True,
    ) -> None:
        """
        Обновить базовый порог на основе исторической производительности.
        
        Если win_rate низкий — повышаем порог (нужна большая уверенность).
        Если win_rate высокий — понижаем порог (модель работает хорошо).
        
        Args:
            symbol_group: группа символа
            regime_trend: тренд
            regime_volatility: волатильность
            timeframe: таймфрейм
            win_rate: процент выигрышей
            sample_size: размер выборки
            auto_save: автоматически сохранять изменения
        """
        if sample_size < 30:
            logger.debug(f"Not enough samples ({sample_size}) to update threshold")
            return

        # Целевой win_rate
        target_wr = 0.55

        # Разница от целевого
        wr_diff = win_rate - target_wr

        # Корректировка (отрицательная если win_rate низкий)
        # Умножаем на -0.1 чтобы низкий WR давал повышение порога
        adjustment = -wr_diff * 0.1

        # Обновляем базовый порог
        if symbol_group in self.config.base_by_symbol_group:
            old_base = self.config.base_by_symbol_group[symbol_group]
            new_base = old_base + adjustment
            new_base = max(0.5, min(0.75, new_base))  # Границы для базы

            self.config.base_by_symbol_group[symbol_group] = new_base
            self.config.calibration_count += 1
            self.config.last_updated = datetime.now(UTC).isoformat()

            logger.info(
                f"Updated base threshold for group {symbol_group}: "
                f"{old_base:.2f} → {new_base:.2f} (WR={win_rate:.1%}, n={sample_size})"
            )

            # Автосохранение
            if auto_save:
                self.save()

        # Очищаем кэш
        self._cache.clear()

    def save(self) -> bool:
        """
        Сохранить текущую конфигурацию в файл.
        
        Returns:
            True если сохранение успешно
        """
        try:
            self._config_path.parent.mkdir(parents=True, exist_ok=True)
            
            data = self.to_dict()
            data["_saved_at"] = datetime.now(UTC).isoformat()
            
            with open(self._config_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            
            logger.info(f"Threshold config saved to {self._config_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to save threshold config: {e}")
            return False

    def _load_from_file(self) -> ThresholdConfig | None:
        """
        Загрузить конфигурацию из файла.
        
        Returns:
            ThresholdConfig или None если файл не существует/повреждён
        """
        try:
            with open(self._config_path, encoding="utf-8") as f:
                data = json.load(f)
            
            return ThresholdConfig(
                base_by_symbol_group={int(k): v for k, v in data.get("base_by_symbol_group", {}).items()},
                trend_adjustment=data.get("trend_adjustment", {}),
                volatility_adjustment=data.get("volatility_adjustment", {}),
                timeframe_adjustment=data.get("timeframe_adjustment", {}),
                min_threshold=data.get("min_threshold", 0.40),
                max_threshold=data.get("max_threshold", 0.75),
                version=data.get("version", "1.0.0"),
                last_updated=data.get("last_updated"),
                calibration_count=data.get("calibration_count", 0),
            )
        except FileNotFoundError:
            return None
        except Exception as e:
            logger.warning(f"Failed to load threshold config from {self._config_path}: {e}")
            return None

    def reset_to_defaults(self, save: bool = True) -> None:
        """Сбросить конфигурацию к значениям по умолчанию."""
        self.config = ThresholdConfig()
        self._cache.clear()
        if save:
            self.save()
        logger.info("Threshold config reset to defaults")

    def to_dict(self) -> dict[str, Any]:
        """Сериализовать конфигурацию."""
        return {
            "base_by_symbol_group": {str(k): v for k, v in self.config.base_by_symbol_group.items()},
            "trend_adjustment": self.config.trend_adjustment,
            "volatility_adjustment": self.config.volatility_adjustment,
            "timeframe_adjustment": self.config.timeframe_adjustment,
            "min_threshold": self.config.min_threshold,
            "max_threshold": self.config.max_threshold,
            "version": self.config.version,
            "last_updated": self.config.last_updated,
            "calibration_count": self.config.calibration_count,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AdaptiveThresholdManager:
        """Десериализовать из словаря."""
        config = ThresholdConfig(
            base_by_symbol_group={int(k): v for k, v in data.get("base_by_symbol_group", {}).items()},
            trend_adjustment=data.get("trend_adjustment", {}),
            volatility_adjustment=data.get("volatility_adjustment", {}),
            timeframe_adjustment=data.get("timeframe_adjustment", {}),
            min_threshold=data.get("min_threshold", 0.45),
            max_threshold=data.get("max_threshold", 0.85),
        )
        return cls(config=config)


# Singleton instance
_threshold_manager: AdaptiveThresholdManager | None = None


def get_threshold_manager() -> AdaptiveThresholdManager:
    """Получить singleton менеджера порогов."""
    global _threshold_manager
    if _threshold_manager is None:
        _threshold_manager = AdaptiveThresholdManager()
    return _threshold_manager


