"""
Сбор данных Order Book (глубины рынка).

Фичи:
- Bid/Ask imbalance
- Spread
- Walls detection (большие заявки)
- Liquidity score
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

import numpy as np

from src.config import Exchange, MarketType, get_logger
from src.data.collectors.base import BaseCollector
from src.data.collectors.factory import get_collector

logger = get_logger(__name__)


@dataclass
class OrderBookFeatures:
    """Фичи из стакана."""

    # Imbalance
    imbalance_top5: float  # bid_vol - ask_vol normalized
    imbalance_top10: float
    imbalance_top20: float

    # Spread
    spread_bps: float  # basis points

    # Walls
    bid_wall_strength: float  # 0-1, наличие крупных bid заявок
    ask_wall_strength: float  # 0-1, наличие крупных ask заявок

    # Liquidity
    liquidity_score: float  # общая ликвидность

    # Volumes
    cumulative_bid_volume: Decimal
    cumulative_ask_volume: Decimal
    volume_ratio: float  # bid_vol / ask_vol

    # Depth
    bid_depth_pct: float  # % отклонение от лучшей цены на N уровней
    ask_depth_pct: float

    def to_dict(self) -> dict[str, float]:
        """Преобразовать в словарь."""
        return {
            "ob_imbalance_top5": self.imbalance_top5,
            "ob_imbalance_top10": self.imbalance_top10,
            "ob_imbalance_top20": self.imbalance_top20,
            "ob_spread_bps": self.spread_bps,
            "ob_bid_wall": self.bid_wall_strength,
            "ob_ask_wall": self.ask_wall_strength,
            "ob_liquidity": self.liquidity_score,
            "ob_volume_ratio": self.volume_ratio,
            "ob_bid_depth_pct": self.bid_depth_pct,
            "ob_ask_depth_pct": self.ask_depth_pct,
        }

    def to_array(self) -> np.ndarray:
        """Преобразовать в numpy array."""
        return np.array([
            self.imbalance_top5,
            self.imbalance_top10,
            self.imbalance_top20,
            self.spread_bps,
            self.bid_wall_strength,
            self.ask_wall_strength,
            self.liquidity_score,
            self.volume_ratio,
            self.bid_depth_pct,
            self.ask_depth_pct,
        ])


class OrderBookCollector:
    """Сбор и обработка данных Order Book."""

    def __init__(self, collector: BaseCollector | None = None) -> None:
        self._collector = collector
        self._wall_threshold = 3.0  # Во сколько раз больше среднего = стена

    async def fetch_features(
        self,
        symbol: str,
        exchange: Exchange,
        market_type: MarketType,
        depth: int = 20,
    ) -> OrderBookFeatures | None:
        """
        Получить фичи из Order Book.
        
        Args:
            symbol: торговая пара
            exchange: биржа
            market_type: тип рынка
            depth: глубина стакана
        
        Returns:
            OrderBookFeatures или None
        """
        collector = self._collector or get_collector(exchange)

        try:
            orderbook = await collector.fetch_order_book(symbol, market_type, depth)

            if not orderbook:
                return None

            bids = orderbook.get('bids', [])
            asks = orderbook.get('asks', [])

            if not bids or not asks:
                return None

            # Преобразуем в numpy
            bids_arr = np.array([[float(p), float(v)] for p, v in bids[:depth]])
            asks_arr = np.array([[float(p), float(v)] for p, v in asks[:depth]])

            return self._calculate_features(bids_arr, asks_arr)

        except Exception as e:
            logger.warning(f"Error fetching orderbook for {symbol}: {e}")
            return None

    def _calculate_features(
        self,
        bids: np.ndarray,
        asks: np.ndarray,
    ) -> OrderBookFeatures:
        """Рассчитать все фичи."""

        # Imbalance на разных уровнях
        imbalance_top5 = self._calculate_imbalance(bids[:5], asks[:5])
        imbalance_top10 = self._calculate_imbalance(bids[:10], asks[:10])
        imbalance_top20 = self._calculate_imbalance(bids, asks)

        # Spread
        best_bid = bids[0, 0]
        best_ask = asks[0, 0]
        spread_bps = (best_ask - best_bid) / best_bid * 10000

        # Walls
        bid_wall = self._detect_wall_strength(bids)
        ask_wall = self._detect_wall_strength(asks)

        # Liquidity
        liquidity = self._calculate_liquidity(bids, asks, best_bid)

        # Volumes
        bid_volume = Decimal(str(bids[:, 1].sum()))
        ask_volume = Decimal(str(asks[:, 1].sum()))
        volume_ratio = float(bids[:, 1].sum() / asks[:, 1].sum()) if asks[:, 1].sum() > 0 else 1.0

        # Depth (отклонение цены)
        bid_depth_pct = (best_bid - bids[-1, 0]) / best_bid * 100 if len(bids) > 1 else 0
        ask_depth_pct = (asks[-1, 0] - best_ask) / best_ask * 100 if len(asks) > 1 else 0

        return OrderBookFeatures(
            imbalance_top5=imbalance_top5,
            imbalance_top10=imbalance_top10,
            imbalance_top20=imbalance_top20,
            spread_bps=spread_bps,
            bid_wall_strength=bid_wall,
            ask_wall_strength=ask_wall,
            liquidity_score=liquidity,
            cumulative_bid_volume=bid_volume,
            cumulative_ask_volume=ask_volume,
            volume_ratio=volume_ratio,
            bid_depth_pct=bid_depth_pct,
            ask_depth_pct=ask_depth_pct,
        )

    def _calculate_imbalance(
        self,
        bids: np.ndarray,
        asks: np.ndarray,
    ) -> float:
        """
        Рассчитать imbalance.
        
        Returns: значение от -1 (больше asks) до 1 (больше bids)
        """
        if len(bids) == 0 or len(asks) == 0:
            return 0.0

        bid_volume = bids[:, 1].sum()
        ask_volume = asks[:, 1].sum()

        total = bid_volume + ask_volume
        if total == 0:
            return 0.0

        return (bid_volume - ask_volume) / total

    def _detect_wall_strength(self, orders: np.ndarray) -> float:
        """
        Определить силу стен (больших заявок).
        
        Returns: 0-1, где 1 = очень сильная стена
        """
        if len(orders) < 3:
            return 0.0

        volumes = orders[:, 1]
        mean_vol = volumes.mean()

        if mean_vol == 0:
            return 0.0

        # Находим заявки, которые значительно больше среднего
        wall_mask = volumes > (mean_vol * self._wall_threshold)

        if not wall_mask.any():
            return 0.0

        # Strength = доля объёма в стенах
        wall_volume = volumes[wall_mask].sum()
        total_volume = volumes.sum()

        return min(wall_volume / total_volume, 1.0)

    def _calculate_liquidity(
        self,
        bids: np.ndarray,
        asks: np.ndarray,
        mid_price: float,
    ) -> float:
        """
        Рассчитать liquidity score.
        
        Высокая ликвидность = много объёма близко к mid price.
        """
        if len(bids) == 0 or len(asks) == 0 or mid_price == 0:
            return 0.0

        # Взвешиваем объём обратно пропорционально расстоянию от mid
        bid_weights = 1 / (1 + np.abs(bids[:, 0] - mid_price) / mid_price * 100)
        ask_weights = 1 / (1 + np.abs(asks[:, 0] - mid_price) / mid_price * 100)

        weighted_bid = (bids[:, 1] * bid_weights).sum()
        weighted_ask = (asks[:, 1] * ask_weights).sum()

        total_weighted = weighted_bid + weighted_ask

        # Нормализуем (логарифм для сглаживания)
        if total_weighted > 0:
            return np.log1p(total_weighted) / 10  # Масштабируем

        return 0.0


async def fetch_orderbook_features(
    symbol: str,
    exchange: Exchange,
    market_type: MarketType,
    depth: int = 20,
) -> OrderBookFeatures | None:
    """
    Удобная функция для получения фичей из стакана.
    
    Args:
        symbol: торговая пара
        exchange: биржа
        market_type: тип рынка
        depth: глубина
    
    Returns:
        OrderBookFeatures или None
    """
    collector = OrderBookCollector()
    return await collector.fetch_features(symbol, exchange, market_type, depth)


