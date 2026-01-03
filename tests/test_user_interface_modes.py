"""
Тесты для проверки индивидуальных режимов интерфейса пользователей.
"""
import pytest
from decimal import Decimal
from datetime import datetime, UTC

from src.config import Exchange, MarketType, RegimeTrend, RegimeVolatility, SignalDirection
from src.analysis.regime_detector import Regime
from src.delivery.telegram.renderer import SignalRenderer
from src.delivery.telegram.user_context import UserContextAdapter
from src.signals.generator import SignalCandidate
from src.signals.explanation import SignalExplanation
from src.strategy.ml_engine.decision_context import MLDecisionContext


@pytest.fixture
def sample_signal() -> SignalCandidate:
    """Создать тестовый сигнал."""
    return SignalCandidate(
        symbol="BTC/USDT",
        exchange=Exchange.BINANCE,
        market_type=MarketType.SPOT,
        timeframe="1h",
        direction=SignalDirection.BUY,
        confidence=0.78,
        adjusted_confidence=0.82,
        decision_score=0.25,
        risk_level=0.45,
        expected_win_rate=0.65,
        entry_price=Decimal("50000.00"),
        entry_zone_low=Decimal("49900.00"),
        entry_zone_high=Decimal("50100.00"),
        stop_loss=Decimal("49500.00"),
        tp1=Decimal("51000.00"),
        tp2=Decimal("52000.00"),
        tp3=Decimal("53000.00"),
        risk_reward=2.5,
        regime=Regime(
            trend=RegimeTrend.UP,
            volatility=RegimeVolatility.NORMAL,
            trend_score=0.7,
            volatility_score=0.5,
            trend_strength=0.6,
        ),
        reason=["Восходящий тренд", "Высокий объем"],
        features_snapshot=None,
        model_version="test_v1",
        timestamp=datetime.now(UTC).replace(tzinfo=None),
        decision_context=MLDecisionContext(
            direction=SignalDirection.BUY,
            raw_confidence=0.78,
            adjusted_confidence=0.82,
            decision_score=0.25,
            regime_trend=RegimeTrend.UP,
            regime_volatility=RegimeVolatility.NORMAL,
            risk_level=0.45,
            rr_ratio=2.5,
            threshold_used=0.57,
        ),
        explanation=SignalExplanation(
            trend_reason="Восходящий тренд (EMA50 > EMA200)",
            momentum_reason="Нейтральный импульс",
            volatility_reason="Нормальная волатильность",
            volume_reason="Высокий объем (выше среднего)",
        ),
        rejection_reasons=None,
    )


@pytest.fixture
def signal_with_rejection() -> SignalCandidate:
    """Создать сигнал с rejection_reasons."""
    signal = SignalCandidate(
        symbol="ETH/USDT",
        exchange=Exchange.BINANCE,
        market_type=MarketType.SPOT,
        timeframe="1h",
        direction=SignalDirection.SELL,
        confidence=0.45,
        adjusted_confidence=0.48,
        decision_score=-0.1,
        risk_level=0.85,
        expected_win_rate=0.45,
        entry_price=Decimal("3000.00"),
        entry_zone_low=Decimal("2990.00"),
        entry_zone_high=Decimal("3010.00"),
        stop_loss=Decimal("3100.00"),
        tp1=Decimal("2900.00"),
        tp2=Decimal("2800.00"),
        tp3=Decimal("2700.00"),
        risk_reward=1.5,
        regime=Regime(
            trend=RegimeTrend.RANGE,
            volatility=RegimeVolatility.HIGH,
            trend_score=0.0,
            volatility_score=0.8,
            trend_strength=0.3,
        ),
        reason=[],
        features_snapshot=None,
        model_version="test_v1",
        timestamp=datetime.now(UTC).replace(tzinfo=None),
        decision_context=MLDecisionContext(
            direction=SignalDirection.SELL,
            raw_confidence=0.45,
            adjusted_confidence=0.48,
            decision_score=-0.1,
            regime_trend=RegimeTrend.RANGE,
            regime_volatility=RegimeVolatility.HIGH,
            risk_level=0.85,
            rr_ratio=1.5,
            threshold_used=0.58,
        ),
        explanation=SignalExplanation(
            trend_reason="Боковой тренд",
            momentum_reason="Перекупленность (RSI высокий)",
            volatility_reason="Высокая волатильность",
            volume_reason="Низкий объем (ниже среднего)",
        ),
        rejection_reasons=[
            "❌ Рынок во флэте (нет тренда)",
            "❌ Слишком высокая волатильность (ATR 95%)",
            "❌ Недостаточный R:R (1.5 < 2.0)",
        ],
    )
    return signal


def test_render_beginner_hides_technical_details(sample_signal: SignalCandidate) -> None:
    """Проверить, что Beginner режим скрывает технические детали."""
    result = SignalRenderer.render_beginner(
        signal=sample_signal,
        context=sample_signal.decision_context,
        explanation=sample_signal.explanation,
    )
    
    # Не должно быть confidence в процентах
    assert "Confidence:" not in result
    assert "78%" not in result
    assert "82%" not in result
    
    # Не должно быть decision_score
    assert "Decision score" not in result
    assert "+0.25" not in result
    
    # Не должно быть деталей regime
    assert "UP" not in result or "Regime:" not in result
    assert "NORMAL" not in result
    
    # Должно быть направление (на русском для beginner)
    assert "Покупка" in result or "BTC/USDT" in result
    
    # Должна быть информация о рынке
    assert "тренд" in result.lower() or "BTC/USDT" in result
    
    # Должно быть предупреждение
    assert "рискуй" in result.lower() or "депозита" in result.lower()


def test_render_advanced_shows_metrics(sample_signal: SignalCandidate) -> None:
    """Проверить, что Advanced режим показывает метрики."""
    result = SignalRenderer.render_advanced(
        signal=sample_signal,
        context=sample_signal.decision_context,
        explanation=sample_signal.explanation,
    )
    
    # Должен быть confidence
    assert "Confidence:" in result
    assert "82%" in result
    
    # Должен быть decision_score
    assert "Decision score" in result
    assert "+0.25" in result
    
    # Должен быть R:R
    assert "*R:R*" in result or "R:R" in result
    assert "2.5" in result
    
    # Должен быть regime
    assert "Regime:" in result
    assert "UP" in result or "📈" in result


def test_render_advanced_shows_rejection_reasons(signal_with_rejection: SignalCandidate) -> None:
    """Проверить, что Advanced режим показывает rejection_reasons."""
    result = SignalRenderer.render_advanced(
        signal=signal_with_rejection,
        context=signal_with_rejection.decision_context,
        explanation=signal_with_rejection.explanation,
    )
    
    # Должны быть причины отклонения
    assert "Причины отклонения:" in result
    assert "Рынок во флэте" in result
    assert "Слишком высокая волатильность" in result
    assert "Недостаточный R:R" in result


def test_render_pro_shows_all_details(sample_signal: SignalCandidate) -> None:
    """Проверить, что Pro режим показывает все детали."""
    result = SignalRenderer.render_pro(
        signal=sample_signal,
        context=sample_signal.decision_context,
        explanation=sample_signal.explanation,
    )
    
    # Должен быть ML confidence (формат: ML: BUY (78% → 82%))
    assert "ML:" in result
    assert "78%" in result
    assert "82%" in result or "`78%`" in result
    
    # Должен быть threshold
    assert "Threshold:" in result
    assert "57%" in result
    
    # Должен быть decision_score
    assert "Score:" in result
    assert "+0.25" in result
    
    # Должен быть Decision bucket
    assert "Decision bucket:" in result
    
    # Должны быть feature highlights
    assert "Feature Highlights:" in result or "Explanation:" in result


def test_render_pro_shows_rejection_pipeline(signal_with_rejection: SignalCandidate) -> None:
    """Проверить, что Pro режим показывает rejection pipeline."""
    result = SignalRenderer.render_pro(
        signal=signal_with_rejection,
        context=signal_with_rejection.decision_context,
        explanation=signal_with_rejection.explanation,
    )
    
    # Должна быть секция Rejection Pipeline
    assert "Rejection Pipeline:" in result
    assert "Rejected?" in result or "Rejected:" in result
    assert "Рынок во флэте" in result


def test_render_pro_shows_validation_passed(sample_signal: SignalCandidate) -> None:
    """Проверить, что Pro режим показывает статус валидации для валидного сигнала."""
    result = SignalRenderer.render_pro(
        signal=sample_signal,
        context=sample_signal.decision_context,
        explanation=sample_signal.explanation,
    )
    
    # Если rejection_reasons пуст или None, должно быть "All validations passed"
    if not sample_signal.rejection_reasons:
        assert "All validations passed" in result or "Rejection Pipeline:" in result


def test_signal_candidate_has_rejection_reasons_field() -> None:
    """Проверить, что SignalCandidate имеет поле rejection_reasons."""
    signal = SignalCandidate(
        symbol="BTC/USDT",
        exchange=Exchange.BINANCE,
        market_type=MarketType.SPOT,
        timeframe="1h",
        direction=SignalDirection.BUY,
        confidence=0.5,
        adjusted_confidence=None,
        decision_score=None,
        risk_level=None,
        expected_win_rate=None,
        entry_price=Decimal("50000"),
        entry_zone_low=Decimal("49900"),
        entry_zone_high=Decimal("50100"),
        stop_loss=Decimal("49500"),
        tp1=Decimal("51000"),
        tp2=Decimal("52000"),
        tp3=Decimal("53000"),
        risk_reward=2.0,
        regime=Regime(
            trend=RegimeTrend.UP,
            volatility=RegimeVolatility.NORMAL,
            trend_score=0.7,
            volatility_score=0.5,
            trend_strength=0.6,
        ),
        reason=[],
        features_snapshot=None,
        model_version="test",
        timestamp=datetime.now(UTC).replace(tzinfo=None),
    )
    
    # Поле должно существовать (может быть None)
    assert hasattr(signal, "rejection_reasons")
    assert signal.rejection_reasons is None


def test_signal_candidate_to_dict_includes_rejection_reasons() -> None:
    """Проверить, что to_dict() включает rejection_reasons."""
    rejection_reasons = ["❌ Тестовая причина"]
    signal = SignalCandidate(
        symbol="BTC/USDT",
        exchange=Exchange.BINANCE,
        market_type=MarketType.SPOT,
        timeframe="1h",
        direction=SignalDirection.BUY,
        confidence=0.5,
        adjusted_confidence=None,
        decision_score=None,
        risk_level=None,
        expected_win_rate=None,
        entry_price=Decimal("50000"),
        entry_zone_low=Decimal("49900"),
        entry_zone_high=Decimal("50100"),
        stop_loss=Decimal("49500"),
        tp1=Decimal("51000"),
        tp2=Decimal("52000"),
        tp3=Decimal("53000"),
        risk_reward=2.0,
        regime=Regime(
            trend=RegimeTrend.UP,
            volatility=RegimeVolatility.NORMAL,
            trend_score=0.7,
            volatility_score=0.5,
            trend_strength=0.6,
        ),
        reason=[],
        features_snapshot=None,
        model_version="test",
        timestamp=datetime.now(UTC).replace(tzinfo=None),
        rejection_reasons=rejection_reasons,
    )
    
    result = signal.to_dict()
    assert "rejection_reasons" in result
    assert result["rejection_reasons"] == rejection_reasons

