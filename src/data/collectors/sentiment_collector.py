"""
Сбор и анализ sentiment из социальных сетей и новостей.

Источники:
- CryptoPanic API (бесплатный, новости)
- Reddit API (бесплатный)
- Альтернативные публичные API

Для production рекомендуется использовать платные API для надёжности.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import aiohttp
import numpy as np

from src.config import get_logger

logger = get_logger(__name__)


@dataclass
class SentimentFeatures:
    """Фичи sentiment анализа."""

    # Агрегированный sentiment
    overall_sentiment: float  # -1 to 1
    sentiment_strength: float  # 0 to 1

    # По источникам
    news_sentiment: float
    social_sentiment: float

    # Volume и активность
    mention_count: int
    mention_velocity: float  # mentions per hour

    # Экстремальные значения
    positive_ratio: float  # % позитивных
    negative_ratio: float  # % негативных
    neutral_ratio: float  # % нейтральных

    # Volatility sentiment
    sentiment_volatility: float  # std dev

    timestamp: datetime = field(default_factory=datetime.utcnow)

    def to_dict(self) -> dict[str, float]:
        """Преобразовать в словарь."""
        return {
            "sent_overall": self.overall_sentiment,
            "sent_strength": self.sentiment_strength,
            "sent_news": self.news_sentiment,
            "sent_social": self.social_sentiment,
            "sent_mention_count": float(self.mention_count),
            "sent_velocity": self.mention_velocity,
            "sent_positive_ratio": self.positive_ratio,
            "sent_negative_ratio": self.negative_ratio,
            "sent_volatility": self.sentiment_volatility,
        }

    def to_array(self) -> np.ndarray:
        """Преобразовать в numpy array."""
        return np.array([
            self.overall_sentiment,
            self.sentiment_strength,
            self.news_sentiment,
            self.social_sentiment,
            self.mention_count / 100,  # Нормализуем
            self.mention_velocity / 10,
            self.positive_ratio,
            self.negative_ratio,
            self.sentiment_volatility,
        ])


class SentimentAnalyzer:
    """
    Анализатор sentiment.
    
    Использует простой rule-based подход для слов.
    Для production рекомендуется использовать transformers.
    """

    def __init__(self) -> None:
        # Простой словарь sentiment слов
        self.positive_words = {
            "bullish", "buy", "long", "moon", "pump", "gains", "profit",
            "surge", "rally", "breakout", "support", "bullrun", "ath",
            "uptrend", "growth", "accumulate", "hodl", "strong", "green",
            "rise", "up", "positive", "win", "success", "boom",
        }

        self.negative_words = {
            "bearish", "sell", "short", "dump", "crash", "loss", "drop",
            "fall", "breakdown", "resistance", "fear", "panic", "red",
            "downtrend", "decline", "weak", "fud", "scam", "rug", "dead",
            "down", "negative", "fail", "bust", "collapse",
        }

    def analyze_text(self, text: str) -> float:
        """
        Анализировать текст и вернуть sentiment score.
        
        Returns: от -1 (очень негативный) до 1 (очень позитивный)
        """
        if not text:
            return 0.0

        text_lower = text.lower()
        words = set(text_lower.split())

        positive_count = len(words & self.positive_words)
        negative_count = len(words & self.negative_words)

        total = positive_count + negative_count
        if total == 0:
            return 0.0

        return (positive_count - negative_count) / total

    def analyze_batch(self, texts: list[str]) -> list[float]:
        """Анализировать список текстов."""
        return [self.analyze_text(t) for t in texts]


class SentimentCollector:
    """
    Сбор sentiment данных из различных источников.
    
    Поддерживаемые источники:
    - CryptoPanic (новости)
    - Reddit (опционально, требует API key)
    - Альтернативные публичные API
    """

    def __init__(
        self,
        cryptopanic_token: str | None = None,
        request_timeout: int = 30,
    ) -> None:
        self.cryptopanic_token = cryptopanic_token
        self.request_timeout = request_timeout
        self.analyzer = SentimentAnalyzer()

        self._session: aiohttp.ClientSession | None = None

    async def _get_session(self) -> aiohttp.ClientSession:
        """Получить aiohttp сессию."""
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=self.request_timeout)
            )
        return self._session

    async def close(self) -> None:
        """Закрыть сессию."""
        if self._session and not self._session.closed:
            await self._session.close()

    async def fetch_features(
        self,
        symbol: str,
        hours: int = 24,
    ) -> SentimentFeatures | None:
        """
        Получить sentiment фичи для символа.
        
        Args:
            symbol: торговая пара (BTC/USDT -> BTC)
            hours: за сколько часов собирать данные
        
        Returns:
            SentimentFeatures или None
        """
        try:
            # Извлекаем базовую валюту
            base_currency = symbol.split("/")[0] if "/" in symbol else symbol
            base_currency = base_currency.replace("USDT", "").replace("USD", "")

            # Собираем из всех источников
            news_items = await self._fetch_cryptopanic(base_currency, hours)

            if not news_items:
                # Возвращаем нейтральные фичи
                return self._create_neutral_features()

            # Анализируем sentiment
            sentiments = self.analyzer.analyze_batch(news_items)

            return self._calculate_features(sentiments, len(news_items), hours)

        except Exception as e:
            logger.warning(f"Error fetching sentiment for {symbol}: {e}")
            return self._create_neutral_features()

    async def _fetch_cryptopanic(
        self,
        currency: str,
        hours: int,
    ) -> list[str]:
        """
        Получить новости с CryptoPanic.
        
        CryptoPanic предоставляет бесплатный API для крипто-новостей.
        """
        try:
            session = await self._get_session()

            # Публичный endpoint (ограниченный)
            url = "https://cryptopanic.com/api/v1/posts/"
            params = {
                "currencies": currency,
                "kind": "news",
                "filter": "hot",
                "public": "true",
            }

            if self.cryptopanic_token:
                params["auth_token"] = self.cryptopanic_token

            async with session.get(url, params=params) as response:
                if response.status != 200:
                    logger.warning(f"CryptoPanic API error: {response.status}")
                    return []

                data = await response.json()

                results = data.get("results", [])

                # Фильтруем по времени
                cutoff = datetime.now(UTC) - timedelta(hours=hours)

                news_items = []
                for item in results:
                    # Извлекаем заголовок и описание
                    title = item.get("title", "")

                    # Проверяем дату
                    created_at = item.get("created_at", "")
                    if created_at:
                        try:
                            dt = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
                            if dt.replace(tzinfo=None) < cutoff:
                                continue
                        except Exception:
                            pass

                    if title:
                        news_items.append(title)

                return news_items

        except Exception as e:
            logger.warning(f"CryptoPanic fetch error: {e}")
            return []

    def _calculate_features(
        self,
        sentiments: list[float],
        mention_count: int,
        hours: int,
    ) -> SentimentFeatures:
        """Рассчитать фичи из списка sentiment scores."""

        if not sentiments:
            return self._create_neutral_features()

        arr = np.array(sentiments)

        # Overall sentiment
        overall = np.mean(arr)

        # Strength (насколько сильные мнения)
        strength = np.mean(np.abs(arr))

        # Ratios
        positive = (arr > 0.1).sum() / len(arr)
        negative = (arr < -0.1).sum() / len(arr)
        neutral = 1 - positive - negative

        # Volatility
        volatility = np.std(arr)

        # Velocity
        velocity = mention_count / hours if hours > 0 else 0

        return SentimentFeatures(
            overall_sentiment=float(overall),
            sentiment_strength=float(strength),
            news_sentiment=float(overall),  # Пока только новости
            social_sentiment=0.0,  # Нет социальных данных
            mention_count=mention_count,
            mention_velocity=velocity,
            positive_ratio=float(positive),
            negative_ratio=float(negative),
            neutral_ratio=float(neutral),
            sentiment_volatility=float(volatility),
        )

    def _create_neutral_features(self) -> SentimentFeatures:
        """Создать нейтральные фичи."""
        return SentimentFeatures(
            overall_sentiment=0.0,
            sentiment_strength=0.0,
            news_sentiment=0.0,
            social_sentiment=0.0,
            mention_count=0,
            mention_velocity=0.0,
            positive_ratio=0.0,
            negative_ratio=0.0,
            neutral_ratio=1.0,
            sentiment_volatility=0.0,
        )


async def fetch_sentiment_features(
    symbol: str,
    hours: int = 24,
    cryptopanic_token: str | None = None,
) -> SentimentFeatures | None:
    """
    Удобная функция для получения sentiment фичей.
    
    Args:
        symbol: торговая пара
        hours: период в часах
        cryptopanic_token: токен CryptoPanic API
    
    Returns:
        SentimentFeatures или None
    """
    collector = SentimentCollector(cryptopanic_token=cryptopanic_token)
    try:
        return await collector.fetch_features(symbol, hours)
    finally:
        await collector.close()


