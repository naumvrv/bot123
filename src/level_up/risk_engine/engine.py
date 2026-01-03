"""
RiskEngine — главный защитник капитала.

Проверяет:
- confidence >= threshold
- R:R >= min_rr
- regime != RANGE (для фьючерсов)
- volatility != HIGH (для фьючерсов)
- whale_risk != HIGH (когда будет реализован)

Может отменить ВСЁ.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from src.config import RegimeTrend, RegimeVolatility, get_logger, get_settings
from src.level_up.risk_engine.contracts import (
    RiskDecision,
    RiskDecisionStatus,
    RiskLimit,
)

if TYPE_CHECKING:
    from src.level_up.data_snapshot.contracts import MarketSnapshot
    from src.level_up.whale_context.contracts import WhaleContextDecision
    from src.signals.generator.signal_generator import SignalCandidate

logger = get_logger(__name__)


@dataclass
class RiskEngineConfig:
    """Конфигурация RiskEngine."""
    
    # Пороги
    min_confidence: float = 0.55
    min_rr: float = 2.0
    
    # Фильтры
    block_range: bool = True
    block_high_volatility: bool = True
    
    # Ограничения вместо блокировки
    range_spot_only: bool = True  # RANGE → только спот
    high_vol_reduced_size: bool = True  # HIGH vol → уменьшенный размер
    
    # ATR percentile порог
    high_vol_atr_threshold: float = 75.0
    
    @classmethod
    def from_settings(cls) -> "RiskEngineConfig":
        """Создать из настроек приложения."""
        settings = get_settings()
        return cls(
            min_confidence=settings.default_confidence_threshold,
            min_rr=settings.default_min_rr,
            high_vol_atr_threshold=settings.atr_high_vol_percentile,
        )


class RiskEngine:
    """
    Risk Engine — главный стопер.
    
    Собирает все проверки и возвращает единое решение:
    ALLOW / LIMIT / BLOCK
    """
    
    def __init__(self, config: RiskEngineConfig | None = None) -> None:
        self.config = config or RiskEngineConfig.from_settings()
    
    def evaluate(
        self,
        candidate: "SignalCandidate",
        snapshot: "MarketSnapshot | None" = None,
        whale_decision: "WhaleContextDecision | None" = None,
    ) -> RiskDecision:
        """
        Оценить сигнал и принять решение.
        
        Args:
            candidate: кандидат на сигнал
            snapshot: срез рынка (опционально, для дополнительных проверок)
            whale_decision: решение WhaleContext (опционально)
            
        Returns:
            RiskDecision с ALLOW/LIMIT/BLOCK
        """
        reasons: list[str] = []
        limits: list[RiskLimit] = []
        
        confidence_ok = True
        rr_ok = True
        regime_ok = True
        volatility_ok = True
        whale_risk_ok = True
        
        # 1. Проверка confidence
        if candidate.confidence < self.config.min_confidence:
            reasons.append(
                f"Недостаточная уверенность модели "
                f"({candidate.confidence:.0%} < {self.config.min_confidence:.0%})"
            )
            confidence_ok = False
        
        # 2. Проверка R:R
        if candidate.risk_reward < self.config.min_rr:
            reasons.append(
                f"Недостаточный R:R "
                f"({candidate.risk_reward:.1f} < {self.config.min_rr:.1f})"
            )
            rr_ok = False
        
        # 3. Проверка режима (RANGE)
        if self.config.block_range and candidate.regime.trend == RegimeTrend.RANGE:
            if self.config.range_spot_only:
                # RANGE → LIMIT (только спот)
                limits.append(RiskLimit.SPOT_ONLY)
                reasons.append("Рынок во флэте — только спот")
            else:
                reasons.append("Рынок во флэте (нет тренда)")
                regime_ok = False
        
        # 4. Проверка волатильности
        if self.config.block_high_volatility:
            atr_pct = 0.0
            if candidate.features_snapshot is not None:
                atr_pct = candidate.features_snapshot.atr_percentile * 100
            
            if atr_pct > self.config.high_vol_atr_threshold:
                if self.config.high_vol_reduced_size:
                    # HIGH vol → LIMIT (уменьшенный размер)
                    limits.append(RiskLimit.REDUCED_SIZE)
                    limits.append(RiskLimit.NO_LEVERAGE)
                    reasons.append(f"Высокая волатильность (ATR {atr_pct:.0f}%) — ограничения")
                else:
                    reasons.append(f"Слишком высокая волатильность (ATR {atr_pct:.0f}%)")
                    volatility_ok = False
        
        # 5. Проверка whale_risk (если доступно)
        if whale_decision is not None and whale_decision.should_block:
            reasons.extend(whale_decision.get_reasons_text())
            whale_risk_ok = False
        
        # Формируем решение
        if not all([confidence_ok, rr_ok, regime_ok, volatility_ok, whale_risk_ok]):
            # Хотя бы одна критическая проверка не пройдена → BLOCK
            logger.debug(
                f"RiskEngine: BLOCK {candidate.symbol} - {', '.join(reasons)}"
            )
            return RiskDecision.block(
                reasons=reasons,
                confidence_ok=confidence_ok,
                rr_ok=rr_ok,
                regime_ok=regime_ok,
                volatility_ok=volatility_ok,
                whale_risk_ok=whale_risk_ok,
            )
        
        if limits:
            # Есть ограничения → LIMIT
            logger.debug(
                f"RiskEngine: LIMIT {candidate.symbol} - {', '.join(reasons)}"
            )
            return RiskDecision.limit(limits=limits, reasons=reasons)
        
        # Всё OK → ALLOW
        logger.debug(f"RiskEngine: ALLOW {candidate.symbol}")
        return RiskDecision.allow()
    
    def evaluate_with_validator_adapter(
        self,
        candidate: "SignalCandidate",
    ) -> RiskDecision:
        """
        Адаптер для использования с текущим SignalValidator.
        
        Позволяет постепенно мигрировать с SignalValidator на RiskEngine.
        
        Args:
            candidate: кандидат на сигнал
            
        Returns:
            RiskDecision
        """
        # Используем данные из candidate напрямую
        return self.evaluate(candidate)

