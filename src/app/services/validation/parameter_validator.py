"""
Валидатор параметров команд.

Проверяет корректность параметров перед передачей в сервисы.
"""
from __future__ import annotations

from src.config import (
    Exchange,
    FrequencyProfile,
    MarketType,
    SelectionMode,
    TimeframeConfig,
    get_logger,
)

logger = get_logger(__name__)


class ParameterValidator:
    """Валидатор параметров для команд."""

    @staticmethod
    def validate_exchange(value: str | Exchange) -> Exchange:
        """
        Валидировать биржу.
        
        Args:
            value: значение биржи (строка или enum)
            
        Returns:
            Exchange enum
            
        Raises:
            ValueError: если значение некорректно
        """
        if isinstance(value, Exchange):
            return value
        
        try:
            return Exchange(value.lower())
        except (ValueError, AttributeError) as e:
            raise ValueError(f"Некорректная биржа: {value}") from e

    @staticmethod
    def validate_market_type(value: str | MarketType) -> MarketType:
        """
        Валидировать тип рынка.
        
        Args:
            value: значение типа рынка
            
        Returns:
            MarketType enum
            
        Raises:
            ValueError: если значение некорректно
        """
        if isinstance(value, MarketType):
            return value
        
        try:
            return MarketType(value.lower())
        except (ValueError, AttributeError) as e:
            raise ValueError(f"Некорректный тип рынка: {value}") from e

    @staticmethod
    def validate_selection_mode(value: str | SelectionMode) -> SelectionMode:
        """
        Валидировать режим отбора.
        
        Args:
            value: значение режима
            
        Returns:
            SelectionMode enum
            
        Raises:
            ValueError: если значение некорректно
        """
        if isinstance(value, SelectionMode):
            return value
        
        try:
            return SelectionMode(value.lower())
        except (ValueError, AttributeError) as e:
            raise ValueError(f"Некорректный режим отбора: {value}") from e

    @staticmethod
    def validate_timeframes(value: list[str]) -> list[str]:
        """
        Валидировать список таймфреймов.
        
        Args:
            value: список таймфреймов
            
        Returns:
            Валидированный список таймфреймов
            
        Raises:
            ValueError: если список пуст или содержит некорректные значения
        """
        if not value:
            raise ValueError("Список таймфреймов не может быть пустым")
        
        valid_timeframes = set(TimeframeConfig.ALL_TIMEFRAMES)
        invalid = [tf for tf in value if tf not in valid_timeframes]
        
        if invalid:
            raise ValueError(f"Некорректные таймфреймы: {', '.join(invalid)}")
        
        return value

    @staticmethod
    def validate_confidence(value: float) -> float:
        """
        Валидировать порог confidence.
        
        Args:
            value: значение confidence
            
        Returns:
            Валидированное значение
            
        Raises:
            ValueError: если значение вне допустимого диапазона
        """
        if not isinstance(value, (int, float)):
            raise ValueError(f"Confidence должен быть числом, получено: {type(value)}")
        
        if value < 0.4 or value > 0.95:
            raise ValueError(f"Confidence должен быть в диапазоне [0.4, 0.95], получено: {value}")
        
        return float(value)

    @staticmethod
    def validate_top_n(value: int) -> int:
        """
        Валидировать количество инструментов.
        
        Args:
            value: количество инструментов
            
        Returns:
            Валидированное значение
            
        Raises:
            ValueError: если значение вне допустимого диапазона
        """
        if not isinstance(value, int):
            raise ValueError(f"top_n должен быть целым числом, получено: {type(value)}")
        
        if value < 5 or value > 100:
            raise ValueError(f"top_n должен быть в диапазоне [5, 100], получено: {value}")
        
        return value

    @staticmethod
    def validate_min_rr(value: float) -> float:
        """
        Валидировать минимальный Risk/Reward.
        
        Args:
            value: значение R:R
            
        Returns:
            Валидированное значение
            
        Raises:
            ValueError: если значение вне допустимого диапазона
        """
        if not isinstance(value, (int, float)):
            raise ValueError(f"min_rr должен быть числом, получено: {type(value)}")
        
        if value < 1.0 or value > 5.0:
            raise ValueError(f"min_rr должен быть в диапазоне [1.0, 5.0], получено: {value}")
        
        return float(value)

    @staticmethod
    def validate_symbol(value: str) -> str:
        """
        Валидировать символ торговой пары.
        
        Args:
            value: символ
            
        Returns:
            Валидированный символ
            
        Raises:
            ValueError: если символ некорректный
        """
        if not isinstance(value, str):
            raise ValueError(f"Символ должен быть строкой, получено: {type(value)}")
        
        value = value.strip().upper()
        
        if not value:
            raise ValueError("Символ не может быть пустым")
        
        if len(value) > 50:
            raise ValueError(f"Символ слишком длинный: {len(value)} символов")
        
        # Проверка допустимых символов
        if not all(c.isalnum() or c in "/-_" for c in value):
            raise ValueError(f"Символ содержит недопустимые символы: {value}")
        
        return value

    @staticmethod
    def validate_timeframe(value: str) -> str:
        """
        Валидировать таймфрейм.
        
        Args:
            value: таймфрейм
            
        Returns:
            Валидированный таймфрейм
            
        Raises:
            ValueError: если таймфрейм некорректный
        """
        if not isinstance(value, str):
            raise ValueError(f"Таймфрейм должен быть строкой, получено: {type(value)}")
        
        if value not in TimeframeConfig.ALL_TIMEFRAMES:
            raise ValueError(f"Некорректный таймфрейм: {value}")
        
        return value

    @staticmethod
    def validate_frequency_profile(value: str | FrequencyProfile) -> FrequencyProfile:
        """
        Валидировать профиль частоты.
        
        Args:
            value: значение профиля
            
        Returns:
            FrequencyProfile enum
            
        Raises:
            ValueError: если значение некорректно
        """
        if isinstance(value, FrequencyProfile):
            return value
        
        try:
            return FrequencyProfile(value.lower())
        except (ValueError, AttributeError) as e:
            raise ValueError(f"Некорректный профиль частоты: {value}") from e


