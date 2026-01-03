"""
Data Transfer Objects для Telegram handlers.

Валидация входных данных на boundary для предотвращения invalid input.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class SymbolInput(BaseModel):
    """
    Валидация ввода символа торговой пары.
    
    Нормализует формат и проверяет допустимые символы.
    """
    
    raw_input: str = Field(..., min_length=2, max_length=50)
    
    @field_validator("raw_input")
    @classmethod
    def validate_symbol(cls, v: str) -> str:
        """Валидация и нормализация символа."""
        # Убираем пробелы и переводим в верхний регистр
        v = v.strip().upper()
        
        # Проверяем допустимые символы (буквы, цифры, /)
        if not all(c.isalnum() or c == "/" for c in v):
            raise ValueError("Символ может содержать только буквы, цифры и /")
        
        return v
    
    def normalize(self) -> str:
        """
        Нормализовать символ в формат SYMBOL/QUOTE.
        
        Returns:
            нормализованный символ (например, "BTC/USDT")
        """
        symbol = self.raw_input
        
        # Если уже есть /, возвращаем как есть
        if "/" in symbol:
            return symbol
        
        # Пытаемся разбить BTCUSDT -> BTC/USDT
        for quote in ["USDT", "BTC", "ETH", "BUSD", "USD"]:
            if symbol.endswith(quote):
                base = symbol[:-len(quote)]
                if base:  # Проверяем что base не пустая
                    return f"{base}/{quote}"
        
        # Если не нашли quote, добавляем /USDT по умолчанию
        return f"{symbol}/USDT"


class TopNSelection(BaseModel):
    """Валидация выбора Top N инструментов."""
    
    value: int = Field(..., ge=5, le=100, description="Количество инструментов")


class ConfidenceSelection(BaseModel):
    """Валидация выбора порога confidence."""
    
    value: float = Field(..., ge=0.40, le=0.95, description="Порог confidence")
    
    def as_percent(self) -> str:
        """Форматировать как процент."""
        return f"{self.value:.0%}"


class MinRRSelection(BaseModel):
    """Валидация выбора минимального Risk/Reward."""
    
    value: float = Field(..., ge=1.0, le=5.0, description="Минимальный R:R")


class CallbackPayload(BaseModel):
    """
    Валидация callback_data from Telegram.
    
    Проверяет что callback_data соответствует ожидаемому формату.
    """
    
    raw_data: str = Field(..., max_length=64)  # Telegram limit для callback_data
    
    @field_validator("raw_data")
    @classmethod
    def validate_format(cls, v: str) -> str:
        """Проверка базового формата."""
        if not v:
            raise ValueError("callback_data не может быть пустым")
        
        # Базовая валидация - допустимые символы
        if not all(c.isalnum() or c in ":_-." for c in v):
            raise ValueError("callback_data содержит недопустимые символы")
        
        return v
    
    def extract_prefix(self) -> str:
        """Извлечь префикс из callback_data (до первого ':')."""
        return self.raw_data.split(":", 1)[0] if ":" in self.raw_data else self.raw_data
    
    def extract_value(self) -> str | None:
        """Извлечь значение из callback_data (после первого ':')."""
        parts = self.raw_data.split(":", 1)
        return parts[1] if len(parts) > 1 else None


class ScanPairCommand(BaseModel):
    """Валидация команды сканирования пары."""
    
    symbol: SymbolInput
    timeframe: Literal["1m", "5m", "15m", "1h", "4h", "1d"] | None = None
    
    def get_normalized_symbol(self) -> str:
        """Получить нормализованный символ."""
        return self.symbol.normalize()


class IntegerInput(BaseModel):
    """Безопасный парсинг целого числа из строки."""
    
    raw_value: str
    min_value: int | None = None
    max_value: int | None = None
    
    @field_validator("raw_value")
    @classmethod
    def validate_numeric(cls, v: str) -> str:
        """Проверка что строка содержит число."""
        try:
            int(v)
        except ValueError:
            raise ValueError(f"'{v}' не является целым числом")
        return v
    
    def value(self) -> int:
        """Получить числовое значение с проверкой диапазона."""
        val = int(self.raw_value)
        
        if self.min_value is not None and val < self.min_value:
            raise ValueError(f"Значение {val} меньше минимального {self.min_value}")
        
        if self.max_value is not None and val > self.max_value:
            raise ValueError(f"Значение {val} больше максимального {self.max_value}")
        
        return val


class FloatInput(BaseModel):
    """Безопасный парсинг числа с плавающей точкой из строки."""
    
    raw_value: str
    min_value: float | None = None
    max_value: float | None = None
    
    @field_validator("raw_value")
    @classmethod
    def validate_numeric(cls, v: str) -> str:
        """Проверка что строка содержит число."""
        try:
            float(v)
        except ValueError:
            raise ValueError(f"'{v}' не является числом")
        return v
    
    def value(self) -> float:
        """Получить числовое значение с проверкой диапазона."""
        val = float(self.raw_value)
        
        if self.min_value is not None and val < self.min_value:
            raise ValueError(f"Значение {val} меньше минимального {self.min_value}")
        
        if self.max_value is not None and val > self.max_value:
            raise ValueError(f"Значение {val} больше максимального {self.max_value}")
        
        return val

