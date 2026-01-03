"""
Model retrain task.

Handles automatic model retraining.
"""
from __future__ import annotations

from src.config import get_logger, get_settings
from src.common.logging import bind_request_id

logger = get_logger(__name__)


async def create_retrain_task(
    symbols: list[str] | None = None,
    days: int = 365,
    model_type: str = "lightgbm",
) -> None:
    """
    Задача для автоматического retrain.
    
    Может быть передана как callback в AutoRetrainScheduler.
    
    Args:
        symbols: List of symbols to train on (uses defaults if None)
        days: Number of days of historical data to use
        model_type: Type of model to train ('lightgbm' or 'randomforest')
    """
    with bind_request_id("task:retrain"):
        from src.app.train import fetch_training_data, prepare_features_and_labels
        from src.config import Exchange, MarketType
        from src.strategy.ml_engine import DataBalancer, train_model

        settings = get_settings()

        symbols = symbols or [
            "BTC/USDT", "ETH/USDT", "BNB/USDT", "SOL/USDT", "XRP/USDT",
            "ADA/USDT", "DOGE/USDT", "MATIC/USDT", "DOT/USDT", "UNI/USDT",
        ]

        try:
            logger.info(f"Fetching training data for {len(symbols)} symbols...")

            df = await fetch_training_data(
                exchange=Exchange.BINANCE,
                market_type=MarketType.SPOT,
                symbols=symbols,
                timeframe="1h",
                days=days,
            )

            logger.info(f"Preparing features from {len(df)} candles...")
            X, y = prepare_features_and_labels(df, "1h")

            logger.info("Balancing classes...")
            balancer = DataBalancer(strategy="adaptive")
            X_balanced, y_balanced = balancer.balance(X.values, y.values)

            logger.info("Training model...")
            model, result = train_model(
                X=X_balanced,
                y=y_balanced,
                model_type=model_type,
                save_path=settings.model_path,
            )

            logger.info(f"Retrain completed: accuracy={result.metrics.accuracy:.3f}")

        except Exception as e:
            logger.error(f"Retrain task failed: {e}")
            raise

