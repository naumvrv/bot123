"""
Валидатор настроек пользователя.

Проверяет корректность настроек перед сохранением.
"""
from __future__ import annotations

from src.app.services.dto import SettingsDTO, UpdateSettingsRequest
from src.app.services.validation.parameter_validator import ParameterValidator
from src.config import get_logger

logger = get_logger(__name__)


class SettingsValidator:
    """Валидатор настроек пользователя."""

    def __init__(self, param_validator: ParameterValidator | None = None) -> None:
        """
        Инициализировать валидатор.
        
        Args:
            param_validator: валидатор параметров (создается новый если None)
        """
        self._param_validator = param_validator or ParameterValidator()

    def validate_settings(self, settings: SettingsDTO) -> SettingsDTO:
        """
        Валидировать настройки.
        
        Args:
            settings: настройки для валидации
            
        Returns:
            Валидированные настройки
            
        Raises:
            ValueError: если настройки некорректны
        """
        # Валидация всех полей
        settings.exchange = self._param_validator.validate_exchange(settings.exchange)
        settings.market_type = self._param_validator.validate_market_type(settings.market_type)
        settings.selection_mode = self._param_validator.validate_selection_mode(settings.selection_mode)
        settings.timeframes = self._param_validator.validate_timeframes(settings.timeframes)
        settings.top_n = self._param_validator.validate_top_n(settings.top_n)
        settings.confidence_threshold = self._param_validator.validate_confidence(settings.confidence_threshold)
        settings.min_rr = self._param_validator.validate_min_rr(settings.min_rr)
        settings.frequency_profile = self._param_validator.validate_frequency_profile(settings.frequency_profile)
        
        if not isinstance(settings.regime_filter_enabled, bool):
            raise ValueError(f"regime_filter_enabled должен быть bool, получено: {type(settings.regime_filter_enabled)}")
        
        return settings

    def validate_update_request(self, request: UpdateSettingsRequest) -> UpdateSettingsRequest:
        """
        Валидировать запрос на обновление настроек.
        
        Args:
            request: запрос на обновление
            
        Returns:
            Валидированный запрос
            
        Raises:
            ValueError: если запрос некорректный
        """
        # Валидация user_id
        if not isinstance(request.user_id, int) or request.user_id <= 0:
            raise ValueError(f"Некорректный user_id: {request.user_id}")
        
        # Валидация полей, если они указаны
        if request.exchange is not None:
            request.exchange = self._param_validator.validate_exchange(request.exchange)
        
        if request.market_type is not None:
            request.market_type = self._param_validator.validate_market_type(request.market_type)
        
        if request.selection_mode is not None:
            request.selection_mode = self._param_validator.validate_selection_mode(request.selection_mode)
        
        if request.timeframes is not None:
            request.timeframes = self._param_validator.validate_timeframes(request.timeframes)
        
        if request.top_n is not None:
            request.top_n = self._param_validator.validate_top_n(request.top_n)
        
        if request.confidence_threshold is not None:
            request.confidence_threshold = self._param_validator.validate_confidence(request.confidence_threshold)
        
        if request.min_rr is not None:
            request.min_rr = self._param_validator.validate_min_rr(request.min_rr)
        
        if request.frequency_profile is not None:
            request.frequency_profile = self._param_validator.validate_frequency_profile(request.frequency_profile)
        
        if request.regime_filter_enabled is not None:
            if not isinstance(request.regime_filter_enabled, bool):
                raise ValueError(
                    f"regime_filter_enabled должен быть bool, получено: {type(request.regime_filter_enabled)}"
                )
        
        return request


