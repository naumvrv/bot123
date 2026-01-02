"""
Генератор торговых сигналов.

Интегрирует:
- MLModel с адаптивным confidence
- AdaptiveThresholdManager для динамических порогов
- ConfidenceAdjuster для корректировки уверенности
- DecisionLogger для логирования и анализа
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pandas as pd

from src.analysis.indicators.core import calculate_atr
from src.analysis.regime_detector import Regime, detect_regime
from src.config import (
    DECISION_BUCKET_NORMAL_THRESHOLD,
    DECISION_BUCKET_STRONG_THRESHOLD,
    DECISION_BUCKET_WEAK_THRESHOLD,
    DecisionBucket,
    MAJOR_ALTS,
    Exchange,
    MarketType,
    RegimeTrend,
    RegimeVolatility,
    SignalDirection,
    SymbolGroup,
    get_logger,
    get_settings,
)
from src.signals.explanation import SignalExplanation
from src.strategy.ml_engine import FeaturesSnapshot, MLDecision, MLModel
from src.strategy.ml_engine.decision_context import MLDecisionContext

logger = get_logger(__name__)


@dataclass
class SignalCandidate:
    """Кандидат на сигнал (до валидации)."""

    symbol: str
    exchange: Exchange
    market_type: MarketType
    timeframe: str

    direction: SignalDirection
    confidence: float

    # Новые поля
    adjusted_confidence: float | None
    decision_score: float | None
    risk_level: float | None
    expected_win_rate: float | None

    entry_price: Decimal
    entry_zone_low: Decimal
    entry_zone_high: Decimal

    stop_loss: Decimal
    tp1: Decimal
    tp2: Decimal
    tp3: Decimal

    risk_reward: float

    regime: Regime
    reason: list[str]
    features_snapshot: FeaturesSnapshot | None

    model_version: str
    timestamp: datetime

    # Новые поля для расширенной аналитики
    decision_context: MLDecisionContext | None = None
    explanation: SignalExplanation | None = None
    rejection_reasons: list[str] | None = None  # Причины отклонения валидатором

    def get_decision_bucket(self) -> DecisionBucket:
        """
        Получить ведро решения на основе decision_score.
        
        Returns:
            DecisionBucket: STRONG, NORMAL или WEAK
        """
        if self.decision_score is None:
            return DecisionBucket.WEAK

        if self.decision_score > DECISION_BUCKET_STRONG_THRESHOLD:
            return DecisionBucket.STRONG
        elif self.decision_score >= DECISION_BUCKET_NORMAL_THRESHOLD:
            return DecisionBucket.NORMAL
        elif self.decision_score >= DECISION_BUCKET_WEAK_THRESHOLD:
            return DecisionBucket.WEAK
        else:
            return DecisionBucket.WEAK

    def to_dict(self) -> dict[str, Any]:
        """Преобразовать в словарь."""
        return {
            "symbol": self.symbol,
            "exchange": self.exchange.value,
            "market_type": self.market_type.value,
            "timeframe": self.timeframe,
            "direction": self.direction.value,
            "confidence": self.confidence,
            "adjusted_confidence": self.adjusted_confidence,
            "decision_score": self.decision_score,
            "risk_level": self.risk_level,
            "expected_win_rate": self.expected_win_rate,
            "entry_price": str(self.entry_price),
            "entry_zone_low": str(self.entry_zone_low),
            "entry_zone_high": str(self.entry_zone_high),
            "stop_loss": str(self.stop_loss),
            "tp1": str(self.tp1),
            "tp2": str(self.tp2),
            "tp3": str(self.tp3),
            "risk_reward": self.risk_reward,
            "regime_trend": self.regime.trend.value,
            "regime_volatility": self.regime.volatility.value,
            "reason": self.reason,
            "model_version": self.model_version,
            "timestamp": self.timestamp.isoformat(),
            "rejection_reasons": self.rejection_reasons,
        }

    def get_quality_score(self) -> float:
        """
        Получить интегральный score качества сигнала.
        
        Учитывает: decision_score, risk_level, risk_reward.
        """
        score = 0.0

        # Decision score (чем выше, тем лучше)
        if self.decision_score is not None:
            score += self.decision_score * 2  # вес 2

        # Risk level (чем ниже, тем лучше)
        if self.risk_level is not None:
            score += (1 - self.risk_level) * 1.5  # вес 1.5

        # Risk/Reward (чем выше, тем лучше, но с убывающей отдачей)
        rr_contribution = min(self.risk_reward / 3.0, 1.0)  # Нормализуем до 3:1
        score += rr_contribution * 1  # вес 1

        # Confidence (базовая уверенность)
        score += self.confidence * 1  # вес 1

        return score


def _get_symbol_group(symbol: str) -> int:
    """Определить группу символа."""
    base = symbol.split("/")[0].upper() if "/" in symbol else symbol.upper()

    if "BTC" in base:
        return SymbolGroup.BTC
    elif "ETH" in base:
        return SymbolGroup.ETH
    elif base in MAJOR_ALTS:
        return SymbolGroup.MAJOR_ALT
    else:
        return SymbolGroup.ALT


class SignalGenerator:
    """Генератор сигналов с адаптивной логикой."""

    def __init__(
        self,
        model: MLModel,
        use_adaptive: bool = True,
    ) -> None:
        self.model = model
        self.settings = get_settings()
        self.use_adaptive = use_adaptive

    def generate(
        self,
        df: pd.DataFrame,
        features: FeaturesSnapshot,
        symbol: str,
        exchange: Exchange,
        market_type: MarketType,
        timeframe: str,
    ) -> SignalCandidate | None:
        """
        Сгенерировать сигнал.

        Args:
            df: DataFrame с OHLCV данными
            features: снимок фич
            symbol: торговая пара
            exchange: биржа
            market_type: тип рынка
            timeframe: таймфрейм

        Returns:
            SignalCandidate или None если HOLD
        """
        # Определяем режим рынка
        regime = detect_regime(df)

        # Конвертируем regime в числовые значения для ML
        regime_trend = {
            RegimeTrend.UP: 1,
            RegimeTrend.DOWN: -1,
            RegimeTrend.RANGE: 0,
        }.get(regime.trend, 0)

        regime_volatility = {
            RegimeVolatility.HIGH: 1,
            RegimeVolatility.LOW: -1,
            RegimeVolatility.NORMAL: 0,
        }.get(regime.volatility, 0)

        symbol_group = _get_symbol_group(symbol)

        # Получаем предсказание от ML с полным контекстом
        decision = self.model.predict_decision(
            features=features.to_array(),
            symbol=symbol,
            timeframe=timeframe,
            regime_trend=regime_trend,
            regime_volatility=regime_volatility,
            symbol_group=symbol_group,
            use_adaptive=self.use_adaptive,
        )

        # Логируем решение
        log_msg = (
            f"{symbol} {timeframe}: ML decision={decision.direction.value}, "
            f"raw_conf={decision.confidence:.0%}"
        )

        if decision.adjusted_confidence is not None:
            log_msg += f", adj_conf={decision.adjusted_confidence:.0%}"
        if decision.decision_score is not None:
            log_msg += f", score={decision.decision_score:+.2f}"
        if decision.risk_level is not None:
            log_msg += f", risk={decision.risk_level:.0%}"

        logger.debug(log_msg)

        # Если HOLD, NO_TRADE или decision_score отрицательный - пропускаем
        if decision.direction == SignalDirection.HOLD:
            logger.debug(f"{symbol} {timeframe}: HOLD (model predicted no movement), skipping")
            return None

        if decision.direction == SignalDirection.NO_TRADE:
            logger.debug(f"{symbol} {timeframe}: NO_TRADE (low confidence), skipping")
            return None

        if not decision.should_trade():
            logger.debug(f"{symbol} {timeframe}: decision_score < 0, skipping")
            return None

        # Рассчитываем уровни
        current_price = Decimal(str(df["close"].iloc[-1]))
        atr = calculate_atr(df["high"], df["low"], df["close"]).iloc[-1]
        atr_decimal = Decimal(str(atr))

        # Entry zone
        entry_zone_width = Decimal(str(self.settings.entry_zone_atr_width)) * atr_decimal

        if decision.direction == SignalDirection.BUY:
            entry_price = current_price
            entry_zone_low = current_price - entry_zone_width
            entry_zone_high = current_price + entry_zone_width / 2

            # SL и TP для BUY
            stop_loss = current_price - Decimal(str(self.settings.k_sl)) * atr_decimal
            full_tp = Decimal(str(self.settings.k_tp)) * atr_decimal

            tp1 = current_price + full_tp * Decimal(str(self.settings.tp1_ratio))
            tp2 = current_price + full_tp * Decimal(str(self.settings.tp2_ratio))
            tp3 = current_price + full_tp * Decimal(str(self.settings.tp3_ratio))

        else:  # SELL
            entry_price = current_price
            entry_zone_low = current_price - entry_zone_width / 2
            entry_zone_high = current_price + entry_zone_width

            # SL и TP для SELL
            stop_loss = current_price + Decimal(str(self.settings.k_sl)) * atr_decimal
            full_tp = Decimal(str(self.settings.k_tp)) * atr_decimal

            tp1 = current_price - full_tp * Decimal(str(self.settings.tp1_ratio))
            tp2 = current_price - full_tp * Decimal(str(self.settings.tp2_ratio))
            tp3 = current_price - full_tp * Decimal(str(self.settings.tp3_ratio))

        # Рассчитываем R:R
        risk = abs(float(current_price - stop_loss))
        reward = abs(float(tp3 - current_price))
        risk_reward = reward / risk if risk > 0 else 0

        # Формируем reason
        reason = self._build_reason(df, features, regime, decision)

        # Создаем MLDecisionContext
        decision_context = self._create_decision_context(
            decision=decision,
            regime=regime,
            risk_reward=risk_reward,
        )

        # Создаем SignalExplanation
        explanation = self._build_explanation(features, regime)

        return SignalCandidate(
            symbol=symbol,
            exchange=exchange,
            market_type=market_type,
            timeframe=timeframe,
            direction=decision.direction,
            confidence=decision.confidence,
            adjusted_confidence=decision.adjusted_confidence,
            decision_score=decision.decision_score,
            risk_level=decision.risk_level,
            expected_win_rate=decision.expected_win_rate,
            entry_price=entry_price,
            entry_zone_low=entry_zone_low,
            entry_zone_high=entry_zone_high,
            stop_loss=stop_loss,
            tp1=tp1,
            tp2=tp2,
            tp3=tp3,
            risk_reward=risk_reward,
            regime=regime,
            reason=reason,
            features_snapshot=features,
            model_version=decision.model_version,
            timestamp=datetime.now(UTC).replace(tzinfo=None),
            decision_context=decision_context,
            explanation=explanation,
        )

    def _build_reason(
        self,
        df: pd.DataFrame,
        features: FeaturesSnapshot,
        regime: Regime,
        decision: MLDecision,
    ) -> list[str]:
        """Построить обоснование сигнала."""
        reasons = []

        # ML decision info
        if decision.decision_score is not None:
            score_str = f"Decision score: {decision.decision_score:+.2f}"
            reasons.append(score_str)

        if decision.expected_win_rate is not None:
            wr_str = f"Expected WR: {decision.expected_win_rate:.0%}"
            reasons.append(wr_str)

        # Тренд
        if features.ema_50_200_ratio > 1:
            reasons.append("Trend: EMA50 > EMA200 (bullish)")
        elif features.ema_50_200_ratio < 1:
            reasons.append("Trend: EMA50 < EMA200 (bearish)")

        # Откат к EMA
        if abs(features.price_ema50_dist) < 0.02:
            reasons.append("Pullback: Price near EMA50")

        # Объём
        if features.vol_ratio > 1:
            reasons.append("Volume: Above average")

        # Режим
        regime_str = f"Regime: {regime.trend.value}/{regime.volatility.value}"
        reasons.append(regime_str)

        # Сила тренда
        if features.trend_strength > 0.5:
            reasons.append(f"Trend strength: {features.trend_strength:.0%}")

        # RSI
        if features.rsi_norm < 0.3:
            reasons.append("RSI: Oversold zone")
        elif features.rsi_norm > 0.7:
            reasons.append("RSI: Overbought zone")

        # BOS
        if features.bos_flag == 1:
            reasons.append("Structure: Bullish BOS")
        elif features.bos_flag == -1:
            reasons.append("Structure: Bearish BOS")

        # Risk level
        if decision.risk_level is not None:
            if decision.risk_level > 0.7:
                reasons.append("⚠️ High risk")
            elif decision.risk_level < 0.3:
                reasons.append("✅ Low risk")

        return reasons

    def _create_decision_context(
        self,
        decision: MLDecision,
        regime: Regime,
        risk_reward: float,
    ) -> MLDecisionContext:
        """
        Создать MLDecisionContext из MLDecision и контекста.
        
        Args:
            decision: решение ML модели
            regime: режим рынка
            risk_reward: коэффициент риск/прибыль
            
        Returns:
            MLDecisionContext
        """
        return MLDecisionContext(
            direction=decision.direction,
            raw_confidence=decision.confidence,
            adjusted_confidence=decision.adjusted_confidence or decision.confidence,
            decision_score=decision.decision_score or 0.0,
            regime_trend=regime.trend,
            regime_volatility=regime.volatility,
            risk_level=decision.risk_level or 0.5,
            rr_ratio=risk_reward,
            threshold_used=decision.threshold_used or 0.5,
        )

    def _build_explanation(
        self,
        features: FeaturesSnapshot,
        regime: Regime,
    ) -> SignalExplanation:
        """
        Построить rule-based объяснение сигнала.
        
        Args:
            features: снимок фич
            regime: режим рынка
            
        Returns:
            SignalExplanation
        """
        # Trend reason
        trend_reason = ""
        if features.ema_50_200_ratio > 1.0:
            trend_reason = "Восходящий тренд (EMA50 > EMA200)"
        elif features.ema_50_200_ratio < 1.0:
            trend_reason = "Нисходящий тренд (EMA50 < EMA200)"
        else:
            trend_reason = "Боковой тренд"

        # Momentum reason
        momentum_reason = ""
        if features.rsi_norm < 0.3:
            momentum_reason = "Перепроданность (RSI низкий)"
        elif features.rsi_norm > 0.7:
            momentum_reason = "Перекупленность (RSI высокий)"
        else:
            momentum_reason = "Нейтральный импульс"

        # Volatility reason
        volatility_reason = ""
        if regime.volatility == RegimeVolatility.HIGH:
            volatility_reason = "Высокая волатильность"
        elif regime.volatility == RegimeVolatility.LOW:
            volatility_reason = "Низкая волатильность"
        else:
            volatility_reason = "Нормальная волатильность"

        # Volume reason
        volume_reason = ""
        if features.vol_ratio > 1.2:
            volume_reason = "Высокий объем (выше среднего)"
        elif features.vol_ratio < 0.8:
            volume_reason = "Низкий объем (ниже среднего)"
        else:
            volume_reason = "Средний объем"

        return SignalExplanation(
            trend_reason=trend_reason,
            momentum_reason=momentum_reason,
            volatility_reason=volatility_reason,
            volume_reason=volume_reason,
        )


class SignalRanker:
    """
    Ранжирование сигналов по качеству.
    
    Используется когда есть несколько кандидатов и нужно выбрать лучшие.
    """

    def __init__(
        self,
        max_signals: int = 5,
        min_quality_score: float = 0.0,
    ) -> None:
        self.max_signals = max_signals
        self.min_quality_score = min_quality_score

    def rank(
        self,
        candidates: list[SignalCandidate],
    ) -> list[SignalCandidate]:
        """
        Отранжировать и отфильтровать сигналы.
        
        Args:
            candidates: список кандидатов
            
        Returns:
            отсортированный и отфильтрованный список
        """
        if not candidates:
            return []

        # Фильтруем по минимальному quality score
        filtered = [
            c for c in candidates
            if c.get_quality_score() >= self.min_quality_score
        ]

        # Сортируем по quality score (descending)
        sorted_candidates = sorted(
            filtered,
            key=lambda c: c.get_quality_score(),
            reverse=True,
        )

        # Возвращаем top N
        return sorted_candidates[:self.max_signals]

    def deduplicate_by_symbol(
        self,
        candidates: list[SignalCandidate],
    ) -> list[SignalCandidate]:
        """
        Оставить только лучший сигнал для каждого символа.
        
        Args:
            candidates: список кандидатов
            
        Returns:
            дедуплицированный список
        """
        # Группируем по символу, оставляем лучший
        best_by_symbol: dict[str, SignalCandidate] = {}

        for c in candidates:
            key = c.symbol
            if key not in best_by_symbol:
                best_by_symbol[key] = c
            elif c.get_quality_score() > best_by_symbol[key].get_quality_score():
                best_by_symbol[key] = c

        return list(best_by_symbol.values())
