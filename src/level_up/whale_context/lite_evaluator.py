"""
WhaleContextLite — оценка системного риска на публичных данных.

Использует только бесплатные/публичные источники:
- Funding Rate (из биржевых API)
- Open Interest (из биржевых API)

НЕ использует (BLOCKED):
- Exchange Flows (требует платных API)
- Stablecoin Flows (требует платных API)
- Liquidations (частично доступно, но ненадёжно)

Результат:
- WhaleContextDecision с risk=LOW/MEDIUM/HIGH
- Никаких сигналов long/short — только risk и причины
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING

from src.config import get_logger
from src.level_up.whale_context.contracts import (
    WhaleContextDecision,
    WhaleContextSnapshot,
    WhaleBias,
    WhaleRisk,
)

if TYPE_CHECKING:
    from src.level_up.data_snapshot.contracts import MarketSnapshot

logger = get_logger(__name__)


@dataclass
class WhaleContextLiteConfig:
    """Конфигурация WhaleContextLite."""
    
    # Funding Rate пороги (в % = 0.01 = 1%)
    # Высокий funding → перегрев лонгов
    funding_high_threshold: float = 0.05  # 0.05% за 8ч = ~5.5% годовых
    funding_extreme_threshold: float = 0.10  # 0.10% = очень высокий
    
    # OI пороги
    # Резкий рост OI без движения цены → leveraged buildup
    oi_change_threshold_pct: float = 10.0  # 10% за 24ч
    price_change_threshold_pct: float = 3.0  # Если цена изменилась < 3%, но OI > 10% → риск
    
    # Divergence: OI вверх, цена вниз (или наоборот)
    oi_price_divergence_threshold: float = 5.0  # OI изменился на 5%+, цена в противоположную сторону
    
    @classmethod
    def default(cls) -> "WhaleContextLiteConfig":
        """Дефолтная конфигурация."""
        return cls()


class WhaleContextLiteEvaluator:
    """
    Lite-версия WhaleContext на публичных данных.
    
    ПРАВИЛО: Whale Context НИКОГДА не даёт сигнал на вход.
    Он может только:
    - Разрешить (risk=LOW/MEDIUM)
    - Запретить (risk=HIGH)
    """
    
    def __init__(self, config: WhaleContextLiteConfig | None = None) -> None:
        self.config = config or WhaleContextLiteConfig.default()
    
    def evaluate(
        self,
        snapshot: "MarketSnapshot",
        price_change_24h_pct: float | None = None,
        oi_change_24h_pct: float | None = None,
    ) -> WhaleContextDecision:
        """
        Оценить системный риск.
        
        Args:
            snapshot: срез рынка (содержит funding_rate_last, open_interest_last)
            price_change_24h_pct: изменение цены за 24ч в %
            oi_change_24h_pct: изменение OI за 24ч в %
            
        Returns:
            WhaleContextDecision
        """
        reasons: list[str] = []
        risk = WhaleRisk.LOW
        bias = WhaleBias.NEUTRAL
        block_longs = False
        block_shorts = False
        
        # Проверяем наличие данных
        has_funding = snapshot.funding_rate_last is not None
        has_oi = snapshot.open_interest_last is not None
        
        if not has_funding and not has_oi:
            # Нет данных → возвращаем нейтральный результат
            return WhaleContextDecision.neutral_unavailable()
        
        # 1. Funding Rate анализ
        if has_funding:
            funding = float(snapshot.funding_rate_last)  # type: ignore
            
            if abs(funding) >= self.config.funding_extreme_threshold:
                # Экстремальный funding → HIGH risk
                risk = WhaleRisk.HIGH
                if funding > 0:
                    reasons.append(f"Экстремально высокий funding rate ({funding:.4%}) → перегрев лонгов")
                    block_longs = True
                    bias = WhaleBias.BEARISH
                else:
                    reasons.append(f"Экстремально низкий funding rate ({funding:.4%}) → перегрев шортов")
                    block_shorts = True
                    bias = WhaleBias.BULLISH
            
            elif abs(funding) >= self.config.funding_high_threshold:
                # Высокий funding → MEDIUM risk
                if risk != WhaleRisk.HIGH:
                    risk = WhaleRisk.MEDIUM
                if funding > 0:
                    reasons.append(f"Высокий funding rate ({funding:.4%})")
                    bias = WhaleBias.BEARISH
                else:
                    reasons.append(f"Низкий funding rate ({funding:.4%})")
                    bias = WhaleBias.BULLISH
        
        # 2. OI + Price Divergence анализ
        if oi_change_24h_pct is not None and price_change_24h_pct is not None:
            # OI растёт, цена стоит → leveraged buildup
            if (
                abs(oi_change_24h_pct) > self.config.oi_change_threshold_pct
                and abs(price_change_24h_pct) < self.config.price_change_threshold_pct
            ):
                if risk != WhaleRisk.HIGH:
                    risk = WhaleRisk.MEDIUM
                reasons.append(
                    f"Leveraged buildup: OI +{oi_change_24h_pct:.1f}%, "
                    f"цена {price_change_24h_pct:+.1f}%"
                )
            
            # OI и цена в противоположных направлениях → divergence
            if (
                abs(oi_change_24h_pct) > self.config.oi_price_divergence_threshold
            ):
                oi_up = oi_change_24h_pct > 0
                price_up = price_change_24h_pct > 0
                
                if oi_up and not price_up:
                    # OI растёт, цена падает → накопление шортов
                    if risk != WhaleRisk.HIGH:
                        risk = WhaleRisk.MEDIUM
                    reasons.append("OI divergence: рост OI на падении цены")
                    bias = WhaleBias.BEARISH
                elif not oi_up and price_up:
                    # OI падает, цена растёт → закрытие шортов
                    reasons.append("Short squeeze признаки: падение OI на росте цены")
        
        # Формируем решение
        if risk == WhaleRisk.HIGH:
            return WhaleContextDecision.block(
                bias=bias,
                reasons=reasons,
                block_longs=block_longs,
                block_shorts=block_shorts,
            )
        
        return WhaleContextDecision(
            bias=bias,
            risk=risk,
            reasons=reasons,
            block_longs=block_longs,
            block_shorts=block_shorts,
            data_available=True,
        )
    
    def evaluate_from_snapshot_only(
        self,
        snapshot: "MarketSnapshot",
    ) -> WhaleContextDecision:
        """
        Упрощённая оценка только из MarketSnapshot (без price/OI change).
        
        Используется когда нет исторических данных для расчёта изменений.
        """
        # Если нет данных по фьючерсам — нейтральный результат
        if not snapshot.has_futures_data:
            return WhaleContextDecision.neutral_unavailable()
        
        return self.evaluate(
            snapshot=snapshot,
            price_change_24h_pct=None,
            oi_change_24h_pct=None,
        )

