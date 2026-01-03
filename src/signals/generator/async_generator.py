"""
Async Signal Generator using ML Worker.

Provides async signal generation that uses the ML Worker process
instead of direct model calls, ensuring proper process isolation
and timeout enforcement.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
import pandas as pd

from src.analysis.indicators.core import calculate_atr
from src.analysis.regime_detector import Regime, detect_regime
from src.config import (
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
from src.ml.runtime import InferenceRequest, InferenceResponse, MLWorkerClient
from src.signals.explanation import SignalExplanation
from src.signals.generator.signal_generator import SignalCandidate, _get_symbol_group
from src.strategy.ml_engine import FeaturesSnapshot
from src.strategy.ml_engine.decision_context import MLDecisionContext

logger = get_logger(__name__)


@dataclass
class AsyncGeneratorResult:
    """Result of async signal generation."""

    candidate: SignalCandidate | None
    error: str | None = None
    inference_time_ms: float = 0.0


class AsyncSignalGenerator:
    """
    Async signal generator using ML Worker.

    Unlike the sync SignalGenerator, this class makes async calls
    to the ML Worker process, benefiting from process isolation
    and real timeout enforcement.
    """

    def __init__(
        self,
        worker_client: MLWorkerClient,
        use_adaptive: bool = True,
    ) -> None:
        """
        Initialize async generator.

        Args:
            worker_client: ML Worker client (required)
            use_adaptive: Use adaptive thresholds
        """
        self._worker_client = worker_client
        self.settings = get_settings()
        self.use_adaptive = use_adaptive

    @property
    def worker_client(self) -> MLWorkerClient:
        """Get worker client."""
        return self._worker_client

    async def generate(
        self,
        df: pd.DataFrame,
        features: FeaturesSnapshot,
        symbol: str,
        exchange: Exchange,
        market_type: MarketType,
        timeframe: str,
    ) -> AsyncGeneratorResult:
        """
        Generate signal asynchronously.

        Args:
            df: DataFrame with OHLCV data
            features: Feature snapshot
            symbol: Trading pair
            exchange: Exchange
            market_type: Market type
            timeframe: Timeframe

        Returns:
            AsyncGeneratorResult with candidate or error
        """
        client = self.worker_client
        if client is None:
            return AsyncGeneratorResult(
                candidate=None,
                error="ML Worker not available",
            )

        if not client.is_running:
            return AsyncGeneratorResult(
                candidate=None,
                error="ML Worker not running",
            )

        if client.is_degraded:
            return AsyncGeneratorResult(
                candidate=None,
                error="ML Worker is in DEGRADED mode",
            )

        # Detect regime
        regime = detect_regime(df)

        # Convert regime to numeric values for ML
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

        # Build inference request
        request = InferenceRequest(
            features=features.to_array().tolist(),
            symbol=symbol,
            timeframe=timeframe,
            regime_trend=regime_trend,
            regime_volatility=regime_volatility,
            symbol_group=symbol_group,
            use_adaptive=self.use_adaptive,
        )

        # Call ML Worker
        response = await client.predict(request)

        if not response.success:
            logger.warning(f"{symbol} {timeframe}: ML inference failed: {response.error}")
            return AsyncGeneratorResult(
                candidate=None,
                error=response.error,
                inference_time_ms=response.inference_time_ms,
            )

        # Log decision
        log_msg = (
            f"{symbol} {timeframe}: ML decision={response.direction}, "
            f"raw_conf={response.confidence:.0%}" if response.confidence else ""
        )

        if response.adjusted_confidence is not None:
            log_msg += f", adj_conf={response.adjusted_confidence:.0%}"
        if response.decision_score is not None:
            log_msg += f", score={response.decision_score:+.2f}"
        if response.risk_level is not None:
            log_msg += f", risk={response.risk_level:.0%}"

        logger.debug(log_msg)

        # Check if we should trade
        direction = SignalDirection(response.direction) if response.direction else SignalDirection.HOLD

        if direction == SignalDirection.HOLD:
            logger.debug(f"{symbol} {timeframe}: HOLD (model predicted no movement), skipping")
            return AsyncGeneratorResult(
                candidate=None,
                inference_time_ms=response.inference_time_ms,
            )

        if direction == SignalDirection.NO_TRADE:
            logger.debug(f"{symbol} {timeframe}: NO_TRADE (low confidence), skipping")
            return AsyncGeneratorResult(
                candidate=None,
                inference_time_ms=response.inference_time_ms,
            )

        # Check decision score
        if response.decision_score is not None and response.decision_score < 0:
            logger.debug(f"{symbol} {timeframe}: decision_score < 0, skipping")
            return AsyncGeneratorResult(
                candidate=None,
                inference_time_ms=response.inference_time_ms,
            )

        # Calculate levels
        current_price = Decimal(str(df["close"].iloc[-1]))
        atr = calculate_atr(df["high"], df["low"], df["close"]).iloc[-1]
        atr_decimal = Decimal(str(atr))

        # Entry zone
        entry_zone_width = Decimal(str(self.settings.entry_zone_atr_width)) * atr_decimal

        if direction == SignalDirection.BUY:
            entry_price = current_price
            entry_zone_low = current_price - entry_zone_width
            entry_zone_high = current_price + entry_zone_width / 2

            # SL and TP for BUY
            stop_loss = current_price - Decimal(str(self.settings.k_sl)) * atr_decimal
            full_tp = Decimal(str(self.settings.k_tp)) * atr_decimal

            tp1 = current_price + full_tp * Decimal(str(self.settings.tp1_ratio))
            tp2 = current_price + full_tp * Decimal(str(self.settings.tp2_ratio))
            tp3 = current_price + full_tp * Decimal(str(self.settings.tp3_ratio))

        else:  # SELL
            entry_price = current_price
            entry_zone_low = current_price - entry_zone_width / 2
            entry_zone_high = current_price + entry_zone_width

            # SL and TP for SELL
            stop_loss = current_price + Decimal(str(self.settings.k_sl)) * atr_decimal
            full_tp = Decimal(str(self.settings.k_tp)) * atr_decimal

            tp1 = current_price - full_tp * Decimal(str(self.settings.tp1_ratio))
            tp2 = current_price - full_tp * Decimal(str(self.settings.tp2_ratio))
            tp3 = current_price - full_tp * Decimal(str(self.settings.tp3_ratio))

        # Calculate R:R
        risk = abs(float(current_price - stop_loss))
        reward = abs(float(tp3 - current_price))
        risk_reward = reward / risk if risk > 0 else 0

        # Build reason
        reason = self._build_reason(features, regime, response)

        # Build decision context
        decision_context = self._create_decision_context(response, regime, risk_reward)

        # Build explanation
        explanation = self._build_explanation(features, regime)

        candidate = SignalCandidate(
            symbol=symbol,
            exchange=exchange,
            market_type=market_type,
            timeframe=timeframe,
            direction=direction,
            confidence=response.confidence or 0.0,
            adjusted_confidence=response.adjusted_confidence,
            decision_score=response.decision_score,
            risk_level=response.risk_level,
            expected_win_rate=response.expected_win_rate,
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
            model_version=response.model_version or "unknown",
            timestamp=datetime.now(UTC).replace(tzinfo=None),
            decision_context=decision_context,
            explanation=explanation,
        )

        return AsyncGeneratorResult(
            candidate=candidate,
            inference_time_ms=response.inference_time_ms,
        )

    def _build_reason(
        self,
        features: FeaturesSnapshot,
        regime: Regime,
        response: InferenceResponse,
    ) -> list[str]:
        """Build signal reasoning."""
        reasons = []

        # ML decision info
        if response.decision_score is not None:
            score_str = f"Decision score: {response.decision_score:+.2f}"
            reasons.append(score_str)

        if response.expected_win_rate is not None:
            wr_str = f"Expected WR: {response.expected_win_rate:.0%}"
            reasons.append(wr_str)

        # Trend
        if features.ema_50_200_ratio > 1:
            reasons.append("Trend: EMA50 > EMA200 (bullish)")
        elif features.ema_50_200_ratio < 1:
            reasons.append("Trend: EMA50 < EMA200 (bearish)")

        # Pullback to EMA
        if abs(features.price_ema50_dist) < 0.02:
            reasons.append("Pullback: Price near EMA50")

        # Regime
        reasons.append(f"Regime: {regime.trend.value} / {regime.volatility.value}")

        return reasons

    def _create_decision_context(
        self,
        response: InferenceResponse,
        regime: Regime,
        risk_reward: float,
    ) -> MLDecisionContext:
        """Create ML decision context."""
        return MLDecisionContext(
            raw_confidence=response.confidence or 0.0,
            adjusted_confidence=response.adjusted_confidence,
            threshold_used=response.threshold_used,
            decision_score=response.decision_score,
            risk_level=response.risk_level,
            expected_win_rate=response.expected_win_rate,
            regime_trend=regime.trend,
            regime_volatility=regime.volatility,
            risk_reward=risk_reward,
        )

    def _build_explanation(
        self,
        features: FeaturesSnapshot,
        regime: Regime,
    ) -> SignalExplanation:
        """Build signal explanation."""
        return SignalExplanation(
            trend_analysis=f"EMA ratio: {features.ema_50_200_ratio:.3f}",
            momentum_analysis=f"RSI: {features.rsi_norm:.2f}",
            volatility_analysis=f"ATR percentile: {features.atr_percentile:.0%}",
            regime_analysis=f"Trend: {regime.trend.value}, Vol: {regime.volatility.value}",
        )

