"""
Скрипт обучения ML модели.

Использование:
    python -m src.app.train --exchange binance --market spot --timeframe 1h
    python -m src.app.train --model-type hybrid --exchange binance --timeframe 1h

Поддерживаемые модели:
    - lightgbm: стандартный LightGBM классификатор
    - random_forest: RandomForest классификатор
    - hybrid: HybridMLModel (classifier + regressor для expected_move)
"""
from __future__ import annotations

import argparse
import asyncio
from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd

from src.backtesting import Labeler
from src.config import (
    Exchange,
    IndicatorConfig,
    MarketType,
    TimeframeConfig,
    get_logger,
    get_settings,
    setup_logging,
)
from src.data.collectors import get_collector
from src.data.collectors.base import BaseCollector
from src.data.preprocessors import clean_ohlcv
from src.strategy.ml_engine import (
    DataBalancer,
    FeatureBuilder,
    train_hybrid_model,
    train_model,
)

logger = get_logger(__name__)


# Расширенный список символов для лучшего обучения
# MATIC в начале для раннего обнаружения проблем
DEFAULT_SYMBOLS = [
    "MATIC/USDT",  # Начинаем с MATIC для раннего обнаружения проблем
    "BTC/USDT", "ETH/USDT", "BNB/USDT", "SOL/USDT", "XRP/USDT",
    "ADA/USDT", "DOGE/USDT", "POL/USDT", "DOT/USDT", "UNI/USDT",
    "AVAX/USDT", "LINK/USDT", "ATOM/USDT", "LTC/USDT", "ETC/USDT",
    "FIL/USDT", "APT/USDT", "ARB/USDT", "OP/USDT", "NEAR/USDT",
]


async def check_and_replace_symbol(
    symbol: str,
    collector: BaseCollector,
    market_type: MarketType,
) -> str:
    """
    Проверить активность символа и заменить при необходимости.
    
    Args:
        symbol: исходный символ
        collector: коллектор данных
        market_type: тип рынка
        
    Returns:
        активный символ (возможно замененный)
    """
    client = await collector._get_client(market_type)
    await client.load_markets()

    # Словарь замен (неактивный -> активный)
    replacements = {
        'MATIC/USDT': 'POL/USDT',
    }

    if symbol in replacements:
        replacement = replacements[symbol]
        if replacement in client.markets:
            market = client.markets[replacement]
            if market.get('active', True):
                logger.info(
                    f"{symbol} is not active, using {replacement} instead"
                )
                await client.close()
                return replacement

    await client.close()
    return symbol


async def fetch_training_data(
    exchange: Exchange,
    market_type: MarketType,
    symbols: list[str],
    timeframe: str,
    days: int = 365,
) -> pd.DataFrame:
    """
    Собрать данные для обучения.

    Args:
        exchange: биржа
        market_type: тип рынка
        symbols: список символов
        timeframe: таймфрейм
        days: количество дней истории

    Returns:
        объединённый DataFrame
    """
    collector = get_collector(exchange)
    end_date = datetime.now(UTC).replace(tzinfo=None)
    start_date = end_date - timedelta(days=days)

    all_data = []
    total_symbols = len(symbols)
    start_time = datetime.now()

    # Загружаем markets один раз для проверки активности символов
    client = await collector._get_client(market_type)
    await client.load_markets()
    await client.close()

    for idx, symbol in enumerate(symbols, 1):
        symbol_start_time = datetime.now()

        # Проверка и замена неактивных символов
        original_symbol = symbol
        symbol = await check_and_replace_symbol(symbol, collector, market_type)

        logger.info(
            f"[{idx}/{total_symbols}] Starting fetch for {symbol} {timeframe} "
            f"(started at {symbol_start_time.strftime('%H:%M:%S')})"
        )

        if symbol != original_symbol:
            logger.info(
                f"[{idx}/{total_symbols}] Symbol replaced: {original_symbol} -> {symbol}"
            )

        try:
            # Проверка активности символа перед загрузкой
            check_client = await collector._get_client(market_type)
            await check_client.load_markets()

            if symbol not in check_client.markets:
                logger.warning(
                    f"[{idx}/{total_symbols}] {symbol} not found in markets, skipping"
                )
                await check_client.close()
                continue

            market = check_client.markets[symbol]
            if not market.get('active', True):
                logger.warning(
                    f"[{idx}/{total_symbols}] {symbol} is not active. "
                    f"Will attempt to load available historical data only."
                )
            await check_client.close()

            # Таймаут для каждого символа: 5 минут
            logger.debug(f"[{idx}/{total_symbols}] {symbol}: Initiating API request...")
            candles = await asyncio.wait_for(
                collector.fetch_ohlcv_history(
                    symbol=symbol,
                    timeframe=timeframe,
                    market_type=market_type,
                    start_date=start_date,
                    end_date=end_date,
                ),
                timeout=300.0,  # 5 минут
            )

            symbol_elapsed = (datetime.now() - symbol_start_time).total_seconds()
            logger.info(
                f"[{idx}/{total_symbols}] {symbol}: Received {len(candles)} candles "
                f"in {symbol_elapsed:.1f}s"
            )

            if len(candles) == 0:
                logger.warning(
                    f"[{idx}/{total_symbols}] {symbol}: No data received - "
                    "market may be inactive or unavailable"
                )
                continue

            if len(candles) < IndicatorConfig.EMA_SLOW + 50:
                logger.warning(
                    f"[{idx}/{total_symbols}] {symbol}: Not enough data - "
                    f"{len(candles)} candles (need at least {IndicatorConfig.EMA_SLOW + 50})"
                )
                continue

            logger.debug(f"[{idx}/{total_symbols}] {symbol}: Processing DataFrame...")
            df = pd.DataFrame([
                {
                    "timestamp": c.timestamp,
                    "open": float(c.open),
                    "high": float(c.high),
                    "low": float(c.low),
                    "close": float(c.close),
                    "volume": float(c.volume),
                    "symbol": symbol,
                }
                for c in candles
            ])

            df = clean_ohlcv(df)
            all_data.append(df)

            symbol_total_time = (datetime.now() - symbol_start_time).total_seconds()
            elapsed_total = (datetime.now() - start_time).total_seconds()
            avg_time_per_symbol = elapsed_total / idx
            remaining_symbols = total_symbols - idx
            estimated_remaining = avg_time_per_symbol * remaining_symbols

            logger.info(
                f"[{idx}/{total_symbols}] {symbol}: ✓ Successfully fetched {len(df)} candles "
                f"in {symbol_total_time:.1f}s | "
                f"Total elapsed: {elapsed_total/60:.1f}min | "
                f"Est. remaining: {estimated_remaining/60:.1f}min"
            )

        except TimeoutError:
            symbol_elapsed = (datetime.now() - symbol_start_time).total_seconds()
            logger.error(
                f"[{idx}/{total_symbols}] {symbol}: ✗ TIMEOUT after {symbol_elapsed:.1f}s "
                f"(>5 minutes) - skipping symbol"
            )
            continue
        except Exception as e:
            symbol_elapsed = (datetime.now() - symbol_start_time).total_seconds()
            logger.error(
                f"[{idx}/{total_symbols}] {symbol}: ✗ ERROR after {symbol_elapsed:.1f}s - {type(e).__name__}: {e}",
                exc_info=True
            )
            continue

    if not all_data:
        raise ValueError("No data collected")

    return pd.concat(all_data, ignore_index=True)


def prepare_features_and_labels(
    df: pd.DataFrame,
    timeframe: str,
    extended: bool = False,
) -> tuple[pd.DataFrame, pd.Series] | tuple[pd.DataFrame, pd.Series, pd.Series]:
    """
    Подготовить фичи и лейблы.

    Args:
        df: DataFrame с OHLCV и symbol
        timeframe: таймфрейм
        extended: если True, возвращает также expected_move для hybrid модели

    Returns:
        (X, y) или (X, y_class, y_reg) для extended=True
    """
    feature_builder = FeatureBuilder()
    labeler = Labeler()

    all_features = []

    for symbol in df["symbol"].unique():
        symbol_df = df[df["symbol"] == symbol].copy()

        if len(symbol_df) < IndicatorConfig.EMA_SLOW + TimeframeConfig.get_horizon(timeframe) + 10:
            continue

        # Строим фичи
        features_df = feature_builder.build_features(symbol_df, symbol, timeframe)

        # Добавляем лейблы (extended или обычные)
        if extended:
            labeled_df = labeler.label_dataframe_extended(symbol_df, timeframe)
            features_df["label"] = labeled_df["label"].values
            features_df["expected_move"] = labeled_df["expected_move"].values
            features_df["risk_level"] = labeled_df["risk_level"].values
        else:
            labeled_df = labeler.label_dataframe(symbol_df, timeframe)
            features_df["label"] = labeled_df["label"].values

        # Убираем первые N строк (недостаточно данных для индикаторов)
        features_df = features_df.iloc[IndicatorConfig.EMA_SLOW + 10:]

        # Убираем последние N строк (нет лейблов)
        horizon = TimeframeConfig.get_horizon(timeframe)
        features_df = features_df.iloc[:-horizon]

        all_features.append(features_df)

    if not all_features:
        raise ValueError("No features generated")

    combined = pd.concat(all_features, ignore_index=True)

    # Выбираем только фичи для ML
    feature_cols = [
        "ema_50_200_ratio", "price_ema50_dist", "ema50_slope", "ema200_slope",
        "hh_hl_flag", "bos_flag", "rsi_norm", "atr_norm", "atr_percentile",
        "candle_body_ratio", "vol_ratio", "vol_delta", "oi_change", "funding_rate",
        "regime_trend", "regime_vol", "trend_strength", "timeframe_id",
        "session_id", "symbol_group",
    ]

    X = combined[feature_cols]
    y = combined["label"]

    if extended:
        y_reg = combined["expected_move"]
        return X, y, y_reg

    return X, y


async def main(args: argparse.Namespace) -> None:
    """Основная функция обучения."""
    settings = get_settings()
    setup_logging(settings)

    exchange = Exchange(args.exchange)
    market_type = MarketType(args.market)
    timeframe = args.timeframe

    # Символы для обучения
    symbols = args.symbols.split(",") if args.symbols else DEFAULT_SYMBOLS

    logger.info("=" * 80)
    logger.info("🚀 STARTING MODEL TRAINING")
    logger.info("=" * 80)
    logger.info(f"Exchange: {exchange.value}")
    logger.info(f"Market: {market_type.value}")
    logger.info(f"Timeframe: {timeframe}")
    logger.info(f"History: {args.days} days")
    logger.info(f"Symbols ({len(symbols)}): {', '.join(symbols)}")
    logger.info(f"Model type: {args.model_type}")
    logger.info(f"Balance: {args.balance} (strategy: {args.balance_strategy if args.balance else 'N/A'})")
    logger.info("=" * 80)

    # Собираем данные
    logger.info("📥 PHASE 1: Fetching training data...")
    data_start_time = datetime.now()
    df = await fetch_training_data(
        exchange=exchange,
        market_type=market_type,
        symbols=symbols,
        timeframe=timeframe,
        days=args.days,
    )
    data_elapsed = (datetime.now() - data_start_time).total_seconds()
    logger.info(f"✓ Data collection complete: {len(df)} total candles in {data_elapsed/60:.1f} minutes")

    # Определяем, нужен ли extended labeling
    is_hybrid = args.model_type == "hybrid"

    # Готовим фичи и лейблы
    logger.info("🔧 PHASE 2: Preparing features and labels...")
    features_start_time = datetime.now()

    if is_hybrid:
        X, y, y_reg = prepare_features_and_labels(df, timeframe, extended=True)
        logger.info("✓ Extended labeling enabled for hybrid model")
    else:
        X, y = prepare_features_and_labels(df, timeframe, extended=False)
        y_reg = None

    features_elapsed = (datetime.now() - features_start_time).total_seconds()

    logger.info(f"✓ Feature engineering complete in {features_elapsed:.1f}s")
    logger.info(f"Training samples: {len(X)}")
    logger.info(f"Features: {len(X.columns)}")
    label_dist = y.value_counts().to_dict()
    logger.info("Label distribution (before balancing):")
    logger.info(f"  HOLD: {label_dist.get(0, 0)} ({label_dist.get(0, 0)/len(y)*100:.1f}%)")
    logger.info(f"  BUY:  {label_dist.get(1, 0)} ({label_dist.get(1, 0)/len(y)*100:.1f}%)")
    logger.info(f"  SELL: {label_dist.get(2, 0)} ({label_dist.get(2, 0)/len(y)*100:.1f}%)")

    # Балансировка классов
    if args.balance and not is_hybrid:
        logger.info(f"⚖️  PHASE 3: Balancing classes with strategy: {args.balance_strategy}")
        balance_start_time = datetime.now()
        balancer = DataBalancer(strategy=args.balance_strategy)
        X_balanced, y_balanced = balancer.balance(X.values, y.values)
        balance_elapsed = (datetime.now() - balance_start_time).total_seconds()
        logger.info(f"✓ Balancing complete in {balance_elapsed:.1f}s")
        logger.info(f"Balanced samples: {len(X_balanced)} (was {len(X)})")
        balanced_dist = dict(zip(*np.unique(y_balanced, return_counts=True)))
        logger.info(f"Balanced distribution: {balanced_dist}")
        y_reg_balanced = None
    elif is_hybrid:
        # Для hybrid модели не балансируем (регрессор не любит balancing)
        logger.info("⚖️  PHASE 3: Skipping balancing for hybrid model (regressor requirement)")
        X_balanced = X.values
        y_balanced = y.values
        y_reg_balanced = y_reg.values if y_reg is not None else None
    else:
        logger.info("⚖️  PHASE 3: Skipping class balancing")
        X_balanced = X.values
        y_balanced = y.values
        y_reg_balanced = None

    # Обучаем модель
    logger.info(f"🤖 PHASE 4: Training {args.model_type} model...")
    train_start_time = datetime.now()

    if is_hybrid:
        # Hybrid model training
        model, result = train_hybrid_model(
            X=X_balanced,
            y_class=y_balanced,
            y_reg=y_reg_balanced,
            save_path=settings.model_path,
        )
        train_elapsed = (datetime.now() - train_start_time).total_seconds()

        logger.info("=" * 80)
        logger.info("✅ HYBRID MODEL TRAINING COMPLETE!")
        logger.info("=" * 80)
        logger.info(f"Model version: {result.model_version}")
        logger.info(f"Training time: {train_elapsed:.1f}s ({train_elapsed/60:.1f} minutes)")
        logger.info("")
        logger.info("📊 CLASSIFIER METRICS:")
        logger.info(f"  Accuracy:        {result.classifier_metrics.accuracy:.3f}")
        logger.info(f"  Precision BUY:   {result.classifier_metrics.precision_buy:.3f}")
        logger.info(f"  Recall BUY:      {result.classifier_metrics.recall_buy:.3f}")
        logger.info(f"  F1 BUY:          {result.classifier_metrics.f1_buy:.3f}")
        logger.info(f"  Precision SELL:  {result.classifier_metrics.precision_sell:.3f}")
        logger.info(f"  Recall SELL:     {result.classifier_metrics.recall_sell:.3f}")
        logger.info(f"  F1 SELL:         {result.classifier_metrics.f1_sell:.3f}")
        if result.classifier_metrics.roc_auc_ovr:
            logger.info(f"  ROC-AUC (OVR):   {result.classifier_metrics.roc_auc_ovr:.3f}")
        logger.info("")
        logger.info("📊 REGRESSOR METRICS:")
        logger.info(f"  MAE:  {result.regressor_metrics.get('mae', 0):.4f}")
        logger.info(f"  MSE:  {result.regressor_metrics.get('mse', 0):.4f}")
        logger.info(f"  RMSE: {result.regressor_metrics.get('rmse', 0):.4f}")
        logger.info(f"  R2:   {result.regressor_metrics.get('r2', 0):.4f}")
        logger.info("")
        logger.info(f"💾 Saved to: {result.artifact_path}")
        logger.info("=" * 80)
    else:
        # Standard model training
        model, result = train_model(
            X=X_balanced,
            y=y_balanced,
            model_type=args.model_type,
            save_path=settings.model_path,
        )
        train_elapsed = (datetime.now() - train_start_time).total_seconds()

        logger.info("=" * 80)
        logger.info("✅ TRAINING COMPLETE!")
        logger.info("=" * 80)
        logger.info(f"Model version: {result.model_version}")
        logger.info(f"Training time: {train_elapsed:.1f}s ({train_elapsed/60:.1f} minutes)")
        logger.info("")
        logger.info("📊 METRICS:")
        logger.info(f"  Accuracy:        {result.metrics.accuracy:.3f}")
        logger.info(f"  Precision BUY:   {result.metrics.precision_buy:.3f}")
        logger.info(f"  Recall BUY:      {result.metrics.recall_buy:.3f}")
        logger.info(f"  F1 BUY:          {result.metrics.f1_buy:.3f}")
        logger.info(f"  Precision SELL:  {result.metrics.precision_sell:.3f}")
        logger.info(f"  Recall SELL:     {result.metrics.recall_sell:.3f}")
        logger.info(f"  F1 SELL:         {result.metrics.f1_sell:.3f}")
        if result.metrics.roc_auc_ovr:
            logger.info(f"  ROC-AUC (OVR):   {result.metrics.roc_auc_ovr:.3f}")
        logger.info("")
        logger.info(f"💾 Saved to: {result.artifact_path}")
        logger.info("=" * 80)


def run() -> None:
    """Точка входа."""
    parser = argparse.ArgumentParser(description="Train ML model")
    parser.add_argument("--exchange", default="binance", choices=["binance", "bybit", "okx"])
    parser.add_argument("--market", default="spot", choices=["spot", "usdt_m", "coin_m"])
    parser.add_argument("--timeframe", default="1h", choices=["1m", "5m", "15m", "1h", "4h", "1d"])
    parser.add_argument("--symbols", default=None, help="Comma-separated symbols")
    parser.add_argument("--days", type=int, default=365, help="Days of history")
    parser.add_argument("--model-type", default="lightgbm", choices=["lightgbm", "random_forest", "hybrid"])
    parser.add_argument(
        "--balance",
        action="store_true",
        default=True,
        help="Enable class balancing (default: True)"
    )
    parser.add_argument(
        "--no-balance",
        dest="balance",
        action="store_false",
        help="Disable class balancing"
    )
    parser.add_argument(
        "--balance-strategy",
        default="adaptive",
        choices=["smote", "adasyn", "smote_tomek", "random_over", "adaptive"],
        help="Balancing strategy (default: adaptive)"
    )

    args = parser.parse_args()
    asyncio.run(main(args))


if __name__ == "__main__":
    run()

