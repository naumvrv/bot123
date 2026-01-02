"""
A/B Testing Framework для сравнения версий модели.

Позволяет:
- Разделять пользователей между вариантами
- Собирать метрики по каждому варианту
- Статистически анализировать результаты
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import numpy as np

from src.config import get_logger
from src.signals.generator import SignalCandidate

logger = get_logger(__name__)


@dataclass
class ABTestVariant:
    """Вариант A/B теста."""

    name: str
    model: Any
    traffic_pct: float  # 0-1
    description: str = ""

    # Метрики
    signals_count: int = 0
    outcomes: dict[str, int] = field(default_factory=lambda: {"tp": 0, "sl": 0, "timeout": 0})
    total_pnl: float = 0.0
    pnl_history: list[float] = field(default_factory=list)

    @property
    def winrate(self) -> float:
        """Процент выигрышных сделок."""
        total = self.outcomes["tp"] + self.outcomes["sl"]
        if total == 0:
            return 0.0
        return self.outcomes["tp"] / total

    @property
    def avg_pnl(self) -> float:
        """Средний P&L."""
        if not self.pnl_history:
            return 0.0
        return np.mean(self.pnl_history)

    @property
    def sharpe_ratio(self) -> float:
        """Sharpe ratio (без risk-free rate)."""
        if len(self.pnl_history) < 2:
            return 0.0
        std = np.std(self.pnl_history)
        if std == 0:
            return 0.0
        return np.mean(self.pnl_history) / std


@dataclass
class ABTestResult:
    """Результат A/B теста."""

    variant_a: str
    variant_b: str

    # Метрики
    a_winrate: float
    b_winrate: float
    a_avg_pnl: float
    b_avg_pnl: float
    a_sharpe: float
    b_sharpe: float

    # Статистика
    t_statistic: float
    p_value: float
    is_significant: bool
    winner: str | None

    # Мета
    a_sample_size: int
    b_sample_size: int
    test_duration_days: float


class ABTestFramework:
    """
    A/B тестирование разных версий модели.
    
    Позволяет сравнивать performance новой модели vs текущей
    на live данных без риска.
    """

    def __init__(
        self,
        significance_level: float = 0.05,
        min_samples_per_variant: int = 30,
    ) -> None:
        self.significance_level = significance_level
        self.min_samples_per_variant = min_samples_per_variant

        self.variants: dict[str, ABTestVariant] = {}
        self.user_assignments: dict[int, str] = {}

        self._start_time: datetime | None = None
        self._is_running = False

    def add_variant(
        self,
        name: str,
        model: Any,
        traffic_pct: float,
        description: str = "",
    ) -> None:
        """
        Добавить вариант модели.
        
        Args:
            name: имя варианта (например, "control", "treatment")
            model: ML модель
            traffic_pct: процент трафика (0-1)
            description: описание варианта
        """
        if self._is_running:
            raise RuntimeError("Cannot add variants while test is running")

        self.variants[name] = ABTestVariant(
            name=name,
            model=model,
            traffic_pct=traffic_pct,
            description=description,
        )

        logger.info(f"Added A/B variant: {name} ({traffic_pct*100:.0f}% traffic)")

    def start(self) -> None:
        """Запустить тест."""
        if not self.variants:
            raise ValueError("No variants added")

        # Проверяем что traffic sums to 1
        total_traffic = sum(v.traffic_pct for v in self.variants.values())
        if abs(total_traffic - 1.0) > 0.01:
            raise ValueError(f"Traffic percentages must sum to 1, got {total_traffic}")

        self._start_time = datetime.now(UTC)
        self._is_running = True

        logger.info(f"A/B test started with {len(self.variants)} variants")

    def stop(self) -> None:
        """Остановить тест."""
        self._is_running = False
        logger.info("A/B test stopped")

    def get_model_for_user(self, user_id: int) -> Any:
        """
        Получить модель для пользователя.
        
        Использует consistent hashing для стабильного распределения.
        
        Args:
            user_id: ID пользователя
        
        Returns:
            модель для этого пользователя
        """
        if not self._is_running:
            # Возвращаем первую модель если тест не запущен
            if self.variants:
                return list(self.variants.values())[0].model
            return None

        # Если уже назначен - возвращаем тот же вариант
        if user_id in self.user_assignments:
            variant_name = self.user_assignments[user_id]
            return self.variants[variant_name].model

        # Иначе назначаем по hash
        variant_name = self._assign_variant(user_id)
        self.user_assignments[user_id] = variant_name

        return self.variants[variant_name].model

    def get_variant_for_user(self, user_id: int) -> str | None:
        """Получить название варианта для пользователя."""
        if user_id in self.user_assignments:
            return self.user_assignments[user_id]
        return None

    def _assign_variant(self, user_id: int) -> str:
        """Назначить вариант пользователю на основе consistent hashing."""
        # Используем hash для deterministic assignment
        hash_input = f"ab_test_{user_id}".encode()
        hash_value = int(hashlib.md5(hash_input).hexdigest(), 16)
        normalized = (hash_value % 10000) / 10000  # 0-1

        cumulative = 0.0
        for variant in self.variants.values():
            cumulative += variant.traffic_pct
            if normalized < cumulative:
                return variant.name

        # Fallback
        return list(self.variants.keys())[0]

    def record_signal(
        self,
        user_id: int,
        signal: SignalCandidate,
    ) -> None:
        """Записать сигнал."""
        variant_name = self.user_assignments.get(user_id)
        if not variant_name or variant_name not in self.variants:
            return

        self.variants[variant_name].signals_count += 1

    def record_outcome(
        self,
        user_id: int,
        signal: SignalCandidate,
        outcome: str,  # "tp", "sl", "timeout"
        pnl: float | None = None,
    ) -> None:
        """
        Записать результат сигнала.
        
        Args:
            user_id: ID пользователя
            signal: сигнал
            outcome: результат
            pnl: P&L (опционально)
        """
        variant_name = self.user_assignments.get(user_id)
        if not variant_name or variant_name not in self.variants:
            return

        variant = self.variants[variant_name]

        if outcome in variant.outcomes:
            variant.outcomes[outcome] += 1

        if pnl is not None:
            variant.total_pnl += pnl
            variant.pnl_history.append(pnl)

    def analyze(self) -> ABTestResult | None:
        """
        Проанализировать результаты A/B теста.
        
        Returns:
            ABTestResult или None если недостаточно данных
        """
        if len(self.variants) != 2:
            logger.warning("A/B analysis requires exactly 2 variants")
            return None

        variant_names = list(self.variants.keys())
        a = self.variants[variant_names[0]]
        b = self.variants[variant_names[1]]

        # Проверяем достаточность данных
        if len(a.pnl_history) < self.min_samples_per_variant:
            logger.warning(f"Variant {a.name} has insufficient samples: {len(a.pnl_history)}")
            return None

        if len(b.pnl_history) < self.min_samples_per_variant:
            logger.warning(f"Variant {b.name} has insufficient samples: {len(b.pnl_history)}")
            return None

        # Статистический тест (Welch's t-test)
        from scipy import stats

        t_stat, p_value = stats.ttest_ind(
            a.pnl_history,
            b.pnl_history,
            equal_var=False,  # Welch's t-test
        )

        is_significant = p_value < self.significance_level

        # Определяем победителя
        winner = None
        if is_significant:
            if a.avg_pnl > b.avg_pnl:
                winner = a.name
            else:
                winner = b.name

        # Длительность теста
        duration_days = 0.0
        if self._start_time:
            duration = datetime.now(UTC) - self._start_time
            duration_days = duration.total_seconds() / 86400

        return ABTestResult(
            variant_a=a.name,
            variant_b=b.name,
            a_winrate=a.winrate,
            b_winrate=b.winrate,
            a_avg_pnl=a.avg_pnl,
            b_avg_pnl=b.avg_pnl,
            a_sharpe=a.sharpe_ratio,
            b_sharpe=b.sharpe_ratio,
            t_statistic=float(t_stat),
            p_value=float(p_value),
            is_significant=is_significant,
            winner=winner,
            a_sample_size=len(a.pnl_history),
            b_sample_size=len(b.pnl_history),
            test_duration_days=duration_days,
        )

    def get_summary(self) -> dict[str, Any]:
        """Получить сводку по A/B тесту."""
        return {
            "is_running": self._is_running,
            "start_time": self._start_time.isoformat() if self._start_time else None,
            "num_users": len(self.user_assignments),
            "variants": {
                name: {
                    "signals": v.signals_count,
                    "outcomes": v.outcomes,
                    "winrate": v.winrate,
                    "avg_pnl": v.avg_pnl,
                    "sharpe": v.sharpe_ratio,
                    "sample_size": len(v.pnl_history),
                }
                for name, v in self.variants.items()
            },
        }

    def reset(self) -> None:
        """Сбросить тест."""
        for variant in self.variants.values():
            variant.signals_count = 0
            variant.outcomes = {"tp": 0, "sl": 0, "timeout": 0}
            variant.total_pnl = 0.0
            variant.pnl_history = []

        self.user_assignments.clear()
        self._start_time = None
        self._is_running = False

        logger.info("A/B test reset")


def create_ab_test(
    control_model: Any,
    treatment_model: Any,
    treatment_traffic: float = 0.5,
) -> ABTestFramework:
    """
    Создать A/B тест с control и treatment.
    
    Args:
        control_model: текущая модель
        treatment_model: новая модель
        treatment_traffic: процент трафика на новую модель
    
    Returns:
        настроенный ABTestFramework
    """
    framework = ABTestFramework()

    framework.add_variant(
        name="control",
        model=control_model,
        traffic_pct=1 - treatment_traffic,
        description="Current production model",
    )

    framework.add_variant(
        name="treatment",
        model=treatment_model,
        traffic_pct=treatment_traffic,
        description="New model under test",
    )

    return framework





