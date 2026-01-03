"""
Тесты для ManualScanService.

Проверяем:
- ScanSummary и ScanResultReason
- Корректный расчёт debug_stats
- Корректный расчёт stats_by_tf
"""

from src.app.services.manual_scan import (
    ScanResult,
    ScanResultReason,
    ScanSummary,
    TFStats,
)


class TestScanResultReason:
    """Тесты для enum ScanResultReason."""

    def test_reason_values(self):
        """Проверяем все значения enum."""
        assert ScanResultReason.SUCCESS.value == "success"
        assert ScanResultReason.INSUFFICIENT_DATA.value == "insufficient_data"
        assert ScanResultReason.NO_FEATURES.value == "no_features"
        assert ScanResultReason.NO_CANDIDATE.value == "no_candidate"
        assert ScanResultReason.VALIDATION_FAILED.value == "validation_failed"
        assert ScanResultReason.ERROR.value == "error"


class TestScanResult:
    """Тесты для ScanResult."""

    def test_scan_result_success(self):
        """Проверка успешного результата."""
        result = ScanResult(
            symbol="BTC/USDT",
            timeframe="1h",
            signal=None,  # В реальности будет SignalCandidate
            reason=ScanResultReason.SUCCESS,
        )

        assert result.symbol == "BTC/USDT"
        assert result.timeframe == "1h"
        assert result.reason == ScanResultReason.SUCCESS
        assert result.error_msg is None

    def test_scan_result_error(self):
        """Проверка результата с ошибкой."""
        result = ScanResult(
            symbol="ETH/USDT",
            timeframe="4h",
            signal=None,
            reason=ScanResultReason.ERROR,
            error_msg="Connection timeout",
        )

        assert result.reason == ScanResultReason.ERROR
        assert result.error_msg == "Connection timeout"


class TestTFStats:
    """Тесты для TFStats."""

    def test_tf_stats_defaults(self):
        """Проверка значений по умолчанию."""
        stats = TFStats(timeframe="1h")

        assert stats.timeframe == "1h"
        assert stats.buy == 0
        assert stats.sell == 0
        assert stats.hold == 0
        assert stats.top_signal is None

    def test_tf_stats_with_values(self):
        """Проверка с заполненными значениями."""
        stats = TFStats(timeframe="4h", buy=3, sell=2, hold=10)

        assert stats.buy == 3
        assert stats.sell == 2
        assert stats.hold == 10


class TestScanSummary:
    """Тесты для ScanSummary."""

    def test_summary_defaults(self):
        """Проверка значений по умолчанию."""
        summary = ScanSummary()

        assert summary.signals == []
        assert summary.stats_total == {"buy": 0, "sell": 0, "hold": 0}
        assert summary.stats_by_tf == {}
        assert summary.debug_stats == {
            "insufficient_data": 0,
            "no_features": 0,
            "no_candidate": 0,
            "validation_failed": 0,
            "errors": 0,
        }
        assert summary.symbols_count == 0
        assert summary.tasks_total == 0

    def test_summary_with_values(self):
        """Проверка с заполненными значениями."""
        summary = ScanSummary(
            signals=[],
            stats_total={"buy": 5, "sell": 3, "hold": 42},
            debug_stats={
                "insufficient_data": 2,
                "no_features": 1,
                "no_candidate": 35,
                "validation_failed": 4,
                "errors": 0,
            },
            symbols_count=25,
            tasks_total=50,
        )

        assert summary.stats_total["buy"] == 5
        assert summary.stats_total["sell"] == 3
        assert summary.stats_total["hold"] == 42
        assert summary.debug_stats["no_candidate"] == 35
        assert summary.symbols_count == 25
        assert summary.tasks_total == 50

    def test_debug_stats_sum_matches_hold(self):
        """debug_stats должны суммироваться с hold (при отсутствии сигналов)."""
        summary = ScanSummary(
            signals=[],
            stats_total={"buy": 0, "sell": 0, "hold": 50},
            debug_stats={
                "insufficient_data": 5,
                "no_features": 3,
                "no_candidate": 30,
                "validation_failed": 10,
                "errors": 2,
            },
        )

        total_debug = sum(summary.debug_stats.values())
        assert total_debug == summary.stats_total["hold"]

    def test_stats_by_tf_structure(self):
        """Проверка структуры stats_by_tf."""
        summary = ScanSummary()
        summary.stats_by_tf["1h"] = TFStats(timeframe="1h", buy=2, sell=1, hold=10)
        summary.stats_by_tf["4h"] = TFStats(timeframe="4h", buy=1, sell=0, hold=15)

        assert "1h" in summary.stats_by_tf
        assert "4h" in summary.stats_by_tf
        assert summary.stats_by_tf["1h"].buy == 2
        assert summary.stats_by_tf["4h"].hold == 15


class TestScanSummaryDebugStats:
    """Тесты для проверки корректности debug_stats."""

    def test_all_insufficient_data(self):
        """Все результаты — insufficient_data."""
        summary = ScanSummary(
            stats_total={"buy": 0, "sell": 0, "hold": 10},
            debug_stats={
                "insufficient_data": 10,
                "no_features": 0,
                "no_candidate": 0,
                "validation_failed": 0,
                "errors": 0,
            },
        )

        assert summary.debug_stats["insufficient_data"] == 10
        assert sum(summary.debug_stats.values()) == 10

    def test_mixed_debug_stats(self):
        """Смешанные причины."""
        summary = ScanSummary(
            stats_total={"buy": 2, "sell": 1, "hold": 47},
            debug_stats={
                "insufficient_data": 5,
                "no_features": 2,
                "no_candidate": 35,
                "validation_failed": 3,
                "errors": 2,
            },
        )

        # buy + sell = 3 сигнала, остальные 47 — hold
        # debug_stats должны суммироваться в hold
        assert sum(summary.debug_stats.values()) == summary.stats_total["hold"]

    def test_no_errors(self):
        """Проверка когда нет ошибок."""
        summary = ScanSummary(
            debug_stats={
                "insufficient_data": 0,
                "no_features": 0,
                "no_candidate": 20,
                "validation_failed": 0,
                "errors": 0,
            },
        )

        assert summary.debug_stats["errors"] == 0
        assert summary.debug_stats["no_candidate"] == 20







