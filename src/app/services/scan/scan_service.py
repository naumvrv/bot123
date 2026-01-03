"""
Scan Service.

Сервис для сканирования рынка.
Обертка над ManualScanService с использованием DTO.
"""
from __future__ import annotations

from decimal import Decimal

from src.app.services.dto import ScanRequest, ScanResponse, ScanSummaryDTO, SignalDTO
from src.app.services.manual_scan import ManualScanService, ScanSummary
from src.app.services.validation.parameter_validator import ParameterValidator
from src.config import get_logger
from src.signals.generator import SignalCandidate

logger = get_logger(__name__)


class ScanService:
    """
    Сервис для сканирования рынка.
    
    Предоставляет бизнес-логику для:
    - Сканирования рынка по настройкам пользователя
    - Преобразования результатов в DTO
    """

    def __init__(
        self,
        manual_scan_service: ManualScanService | None = None,
        validator: ParameterValidator | None = None,
    ) -> None:
        """
        Инициализировать сервис.
        
        Args:
            manual_scan_service: сервис ручного сканирования (создается новый если None)
            validator: валидатор параметров (создается новый если None)
        """
        self._manual_scan = manual_scan_service or ManualScanService()
        self._validator = validator or ParameterValidator()

    async def scan_market(self, request: ScanRequest) -> ScanResponse:
        """
        Выполнить сканирование рынка.
        
        Args:
            request: запрос на сканирование
            
        Returns:
            Ответ с результатами сканирования
        """
        try:
            # Валидация параметров
            request.exchange = self._validator.validate_exchange(request.exchange)
            request.market_type = self._validator.validate_market_type(request.market_type)
            request.mode = self._validator.validate_selection_mode(request.mode)
            request.timeframes = self._validator.validate_timeframes(request.timeframes)
            request.top_n = self._validator.validate_top_n(request.top_n)
            request.confidence_threshold = self._validator.validate_confidence(request.confidence_threshold)
            request.min_rr = self._validator.validate_min_rr(request.min_rr)
            
            # Выполнить сканирование
            summary = await self._manual_scan.scan_market(
                exchange=request.exchange,
                market_type=request.market_type,
                mode=request.mode,
                timeframes=request.timeframes,
                top_n=request.top_n,
                confidence_threshold=request.confidence_threshold,
                min_rr=request.min_rr,
                regime_filter_enabled=request.regime_filter_enabled,
                progress_callback=None,  # Progress будет обрабатываться на уровне handler
            )
            
            # Преобразовать результаты в DTO
            signals_dto = [self._signal_candidate_to_dto(signal) for signal in summary.signals]
            
            summary_dto = ScanSummaryDTO(
                signals_count=len(summary.signals),
                symbols_scanned=summary.stats_total.get("symbols_scanned", 0),
                duration_seconds=summary.duration_seconds,
                stats_by_tf={
                    tf: {
                        "buy": stats.buy,
                        "sell": stats.sell,
                        "hold": stats.hold,
                    }
                    for tf, stats in summary.stats_by_tf.items()
                },
                debug_stats=summary.debug_stats,
            )
            
            return ScanResponse(
                success=True,
                signals=signals_dto,
                summary=summary_dto,
            )
        
        except ValueError as e:
            # Ошибки валидации
            logger.warning(f"Validation error in scan request: {e}")
            return ScanResponse(
                success=False,
                error=f"Ошибка валидации: {str(e)}",
            )
        except Exception as e:
            logger.error(f"Error scanning market: {e}", exc_info=True)
            return ScanResponse(
                success=False,
                error=str(e),
            )

    def _signal_candidate_to_dto(self, candidate: SignalCandidate) -> SignalDTO:
        """
        Преобразовать SignalCandidate в SignalDTO.
        
        Args:
            candidate: кандидат на сигнал
            
        Returns:
            SignalDTO
        """
        return SignalDTO(
            symbol=candidate.symbol,
            timeframe=candidate.timeframe,
            direction=candidate.direction,
            confidence=candidate.confidence,
            entry_price=float(candidate.entry_price),
            entry_zone_low=float(candidate.entry_zone_low),
            entry_zone_high=float(candidate.entry_zone_high),
            stop_loss=float(candidate.stop_loss),
            tp1=float(candidate.tp1),
            tp2=float(candidate.tp2) if candidate.tp2 else None,
            tp3=float(candidate.tp3) if candidate.tp3 else None,
            risk_reward=candidate.risk_reward,
            regime_trend=candidate.regime.trend.value if candidate.regime else None,
            regime_volatility=candidate.regime.volatility.value if candidate.regime else None,
            reason=candidate.reason,
            model_version=candidate.model_version,
        )

