"""
Whale Context контракты.

⚠️ BLOCKED: контракты готовы, но реализация ожидает источники данных.

Требуемые источники по ТЗ:
1. Exchange Flows (inflow/outflow BTC/ETH)
2. Stablecoin Flows (USDT/USDC inflow)
3. Funding Pressure (есть в текущих коллекторах)
4. OI Divergence (OI есть, divergence нужно рассчитывать)
5. Liquidation Risk (нет источника)

Блокер: Exchange Flows и Stablecoin Flows требуют платные API
(Glassnode, CryptoQuant) или агрегаторы с задержкой.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from datetime import datetime, UTC


class WhaleRisk(str, Enum):
    """Уровень риска от китов."""
    
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class WhaleBias(str, Enum):
    """Направление давления китов."""
    
    BULLISH = "bullish"
    BEARISH = "bearish"
    NEUTRAL = "neutral"


@dataclass(frozen=True)
class WhaleContextSnapshot:
    """
    Снимок контекста крупных игроков.
    
    Содержит сырые данные для анализа.
    """
    
    # Exchange Flows (BLOCKED - нет источника)
    exchange_inflow_btc: Decimal | None = None
    exchange_outflow_btc: Decimal | None = None
    exchange_net_flow_btc: Decimal | None = None
    
    # Stablecoin Flows (BLOCKED - нет источника)
    stablecoin_inflow: Decimal | None = None
    
    # Funding Pressure (AVAILABLE)
    funding_rate: Decimal | None = None
    funding_rate_percentile: float | None = None  # vs historical
    
    # Open Interest (AVAILABLE)
    open_interest: Decimal | None = None
    open_interest_change_24h: float | None = None  # %
    
    # Price context for divergence
    price_change_24h: float | None = None  # %
    
    # Liquidation Risk (BLOCKED - нет источника)
    liquidation_cluster_distance: float | None = None  # % to nearest cluster
    
    # Метаданные
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
    data_completeness: float = 0.0  # 0-1, сколько данных доступно
    
    @property
    def has_exchange_flows(self) -> bool:
        """Есть ли данные о flows."""
        return self.exchange_net_flow_btc is not None
    
    @property
    def has_funding_data(self) -> bool:
        """Есть ли данные о funding."""
        return self.funding_rate is not None
    
    @property
    def has_oi_data(self) -> bool:
        """Есть ли данные о OI."""
        return self.open_interest is not None
    
    def to_dict(self) -> dict:
        """Преобразовать в словарь."""
        return {
            "exchange_inflow_btc": str(self.exchange_inflow_btc) if self.exchange_inflow_btc else None,
            "exchange_outflow_btc": str(self.exchange_outflow_btc) if self.exchange_outflow_btc else None,
            "exchange_net_flow_btc": str(self.exchange_net_flow_btc) if self.exchange_net_flow_btc else None,
            "stablecoin_inflow": str(self.stablecoin_inflow) if self.stablecoin_inflow else None,
            "funding_rate": str(self.funding_rate) if self.funding_rate else None,
            "funding_rate_percentile": self.funding_rate_percentile,
            "open_interest": str(self.open_interest) if self.open_interest else None,
            "open_interest_change_24h": self.open_interest_change_24h,
            "price_change_24h": self.price_change_24h,
            "liquidation_cluster_distance": self.liquidation_cluster_distance,
            "data_completeness": self.data_completeness,
        }


@dataclass(frozen=True)
class WhaleContextDecision:
    """
    Решение на основе Whale Context.
    
    ВАЖНО: WhaleContext НИКОГДА не даёт сигнал на вход.
    Он может только:
    - Разрешить (risk=LOW/MEDIUM)
    - Запретить (risk=HIGH)
    """
    
    # Главные выходы
    bias: WhaleBias
    risk: WhaleRisk
    
    # Причины (для UX)
    reasons: list[str] = field(default_factory=list)
    
    # Ограничения
    block_longs: bool = False  # Запретить лонги (high funding)
    block_shorts: bool = False  # Запретить шорты
    
    # Метаданные
    data_available: bool = False  # Были ли данные для анализа
    
    @property
    def should_block(self) -> bool:
        """Нужно ли блокировать сделки."""
        return self.risk == WhaleRisk.HIGH
    
    def get_reasons_text(self) -> list[str]:
        """Получить причины в виде текста."""
        return self.reasons
    
    def to_dict(self) -> dict:
        """Преобразовать в словарь."""
        return {
            "bias": self.bias.value,
            "risk": self.risk.value,
            "reasons": self.reasons,
            "block_longs": self.block_longs,
            "block_shorts": self.block_shorts,
            "data_available": self.data_available,
            "should_block": self.should_block,
        }
    
    @classmethod
    def neutral_unavailable(cls) -> "WhaleContextDecision":
        """
        Создать нейтральное решение при отсутствии данных.
        
        BLOCKED: пока нет источников данных, возвращаем нейтральный результат.
        Это НЕ включает WhaleContext в decision-flow.
        """
        return cls(
            bias=WhaleBias.NEUTRAL,
            risk=WhaleRisk.MEDIUM,  # Средний риск по умолчанию
            reasons=["Whale data unavailable"],
            data_available=False,
        )
    
    @classmethod
    def allow(
        cls,
        bias: WhaleBias,
        risk: WhaleRisk = WhaleRisk.LOW,
        reasons: list[str] | None = None,
    ) -> "WhaleContextDecision":
        """Создать решение ALLOW."""
        return cls(
            bias=bias,
            risk=risk,
            reasons=reasons or [],
            data_available=True,
        )
    
    @classmethod
    def block(
        cls,
        bias: WhaleBias,
        reasons: list[str],
        block_longs: bool = False,
        block_shorts: bool = False,
    ) -> "WhaleContextDecision":
        """Создать решение BLOCK (risk=HIGH)."""
        return cls(
            bias=bias,
            risk=WhaleRisk.HIGH,
            reasons=reasons,
            block_longs=block_longs,
            block_shorts=block_shorts,
            data_available=True,
        )

