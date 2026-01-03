# ML Model Technical Specification

## 1. Executive Summary

### 1.1 Overview

The Crypto Signal Bot employs a **multiclass classification machine learning model** to generate trading signals for cryptocurrency markets. The model predicts three classes: **HOLD** (no trade), **BUY** (long position), and **SELL** (short position) based on technical indicators and market regime features.

### 1.2 Key Characteristics

- **Model Type**: Multiclass Classifier (RandomForest / LightGBM)
- **Input Features**: 18 technical and contextual features
- **Output Classes**: 3 (HOLD=0, BUY=1, SELL=2)
- **Confidence Calculation**: `max(P(BUY), P(SELL))`
- **Adaptive Thresholds**: Context-aware confidence thresholds based on market regime
- **Training Data**: 365 days of OHLCV data from multiple exchanges (Binance, Bybit, OKX)
- **Time-based Split**: 60% train, 20% validation, 20% test
- **Class Balancing**: Adaptive strategy selection (SMOTE, ADASYN, etc.)

### 1.3 Core Capabilities

1. **Signal Generation**: Predicts trading direction with confidence scores
2. **Adaptive Thresholds**: Adjusts confidence thresholds based on:
   - Symbol group (BTC, ETH, Major Alt, Alt)
   - Market regime (trend direction, volatility level)
   - Timeframe
3. **Confidence Adjustment**: Calibrates raw model confidence using historical performance
4. **Risk Assessment**: Calculates risk levels based on ATR percentile
5. **Multi-exchange Support**: Works with Binance, Bybit, and OKX data

### 1.4 Limitations

- Model does not account for news/events
- Dependent on data quality from exchanges
- Requires regular retraining (weekly recommended)
- Limited to technical analysis features only
- Inference latency depends on feature calculation time

---

## 2. Model Architecture

### 2.1 General Architecture

The system uses a **supervised learning approach** with a multiclass classifier:

```
Input: OHLCV Data (18 features)
  ↓
Feature Engineering
  ↓
ML Model (RandomForest / LightGBM)
  ↓
Probability Distribution [P(HOLD), P(BUY), P(SELL)]
  ↓
Confidence Calculation: max(P(BUY), P(SELL))
  ↓
Confidence Adjustment (regime, volatility, calibration)
  ↓
Adaptive Threshold Lookup
  ↓
Final Decision: adjusted_confidence >= threshold ? direction : HOLD
```

### 2.2 Model Types

#### 2.2.1 RandomForest Classifier (Current Production)

- **Implementation**: `sklearn.ensemble.RandomForestClassifier`
- **Parameters**:
  - `n_estimators`: 100
  - `max_depth`: 10
  - `min_samples_split`: 5
  - `min_samples_leaf`: 2
  - `class_weight`: balanced (or custom)
  - `random_state`: 42

#### 2.2.2 LightGBM Classifier (Alternative)

- **Implementation**: `lightgbm.LGBMClassifier`
- **Parameters**:
  - `objective`: multiclass
  - `num_class`: 3
  - `num_leaves`: 31
  - `learning_rate`: 0.05
  - `lambda_l1`: 0.01 (L1 regularization)
  - `lambda_l2`: 0.01 (L2 regularization)
  - `feature_fraction`: 0.8
  - `bagging_fraction`: 0.8

#### 2.2.3 Hybrid Model (Optional)

- **Classifier**: Predicts direction (BUY/SELL/HOLD)
- **Regressor**: Predicts expected move percentage
- **Combined Output**: Direction + expected movement + risk level

### 2.3 System Components

#### 2.3.1 MLModel Class

**Location**: [`src/strategy/ml_engine/model.py`](src/strategy/ml_engine/model.py)

Main wrapper class that:
- Trains and loads models
- Makes predictions with full context
- Integrates with adaptive thresholds and confidence adjustment
- Handles model versioning

**Key Methods**:
- `train()`: Train model with time-based split
- `predict_decision()`: Full prediction with adaptive logic
- `save()` / `load()`: Model persistence

#### 2.3.2 FeatureBuilder Class

**Location**: [`src/strategy/ml_engine/features.py`](src/strategy/ml_engine/features.py)

Builds 18 features from OHLCV data:
- Trend & Structure (6 features)
- Momentum & Volatility (4 features)
- Volume & Liquidity (4 features)
- Market Regime (3 features)
- Context (3 features)

#### 2.3.3 AdaptiveThresholdManager

**Location**: [`src/strategy/ml_engine/threshold_manager.py`](src/strategy/ml_engine/threshold_manager.py)

Manages context-aware confidence thresholds:
- Base thresholds by symbol group
- Adjustments for trend regime (UP/DOWN/RANGE)
- Adjustments for volatility (HIGH/NORMAL/LOW)
- Adjustments for timeframe
- Persistent configuration (JSON)

#### 2.3.4 ConfidenceAdjuster

**Location**: [`src/strategy/ml_engine/confidence_adjuster.py`](src/strategy/ml_engine/confidence_adjuster.py)

Adjusts raw model confidence based on:
- Historical win rate in current regime
- Volatility multiplier
- Calibration offset (if model is overconfident/underconfident)

### 2.4 Data Flow Diagram

```mermaid
flowchart TD
    A[OHLCV Data] --> B[FeatureBuilder]
    B --> C[18 Features Array]
    C --> D[MLModel.predict_proba]
    D --> E[Probabilities: P_HOLD, P_BUY, P_SELL]
    E --> F[Raw Confidence = max P_BUY, P_SELL]
    F --> G[ConfidenceAdjuster]
    G --> H[Adjusted Confidence]
    H --> I[ThresholdManager.get_threshold]
    I --> J[Context-Aware Threshold]
    H --> K{Adjusted >= Threshold?}
    J --> K
    K -->|Yes| L[Signal: BUY/SELL]
    K -->|No| M[Signal: HOLD/NO_TRADE]
    L --> N[SignalValidator]
    M --> N
    N --> O[Final Signal]
```

---

## 3. Feature Engineering

### 3.1 Feature Groups (18 Total Features)

#### 3.1.1 Trend & Structure (6 features)

1. **`ema_50_200_ratio`**
   - Formula: `EMA(50) / EMA(200)`
   - Description: Ratio of fast to slow EMA. >1 indicates uptrend, <1 indicates downtrend
   - Range: Typically 0.8 - 1.2

2. **`price_ema50_dist`**
   - Formula: `(close - EMA(50)) / close`
   - Description: Distance of price from fast EMA, normalized by price
   - Range: -0.1 to 0.1 (typically)

3. **`ema50_slope`**
   - Formula: `slope(EMA(50), period=5)`
   - Description: Rate of change of fast EMA
   - Range: -0.01 to 0.01 per period

4. **`ema200_slope`**
   - Formula: `slope(EMA(200), period=5)`
   - Description: Rate of change of slow EMA
   - Range: -0.01 to 0.01 per period

5. **`hh_hl_flag`**
   - Formula: Binary flag from `detect_higher_highs_lows()`
   - Description: 1 if higher highs and higher lows detected (uptrend structure), 0 otherwise
   - Range: 0 or 1

6. **`bos_flag`**
   - Formula: Binary flag from `detect_break_of_structure()`
   - Description: 1 if break of structure detected, 0 otherwise
   - Range: 0 or 1

#### 3.1.2 Momentum & Volatility (4 features)

7. **`rsi_norm`**
   - Formula: `RSI(14) / 100`
   - Description: Normalized RSI indicator (0-1 scale)
   - Range: 0.0 to 1.0
   - Interpretation: >0.7 = overbought, <0.3 = oversold

8. **`atr_norm`**
   - Formula: `ATR(14) / close`
   - Description: Normalized ATR (volatility relative to price)
   - Range: 0.0 to 0.1 (typically)

9. **`atr_percentile`**
   - Formula: `percentile(ATR, window=100) / 100`
   - Description: ATR percentile over rolling window (0-1 scale)
   - Range: 0.0 to 1.0
   - Interpretation: >0.75 = high volatility, <0.25 = low volatility

10. **`candle_body_ratio`**
    - Formula: `abs(close - open) / (high - low)`
    - Description: Ratio of candle body to total range
    - Range: 0.0 to 1.0
    - Interpretation: Higher = stronger directional move

#### 3.1.3 Volume & Liquidity (4 features)

11. **`vol_ratio`**
    - Formula: `volume / volume_ma(20)`
    - Description: Current volume relative to average
    - Range: 0.0 to 5.0 (typically)
    - Interpretation: >1.5 = high volume, <0.5 = low volume

12. **`vol_delta`**
    - Formula: `(volume - volume.shift(1)) / volume.shift(1)`
    - Description: Rate of change of volume
    - Range: -1.0 to 5.0 (typically)

13. **`oi_change`**
    - Formula: `(OI - OI.shift(1)) / OI.shift(1)`
    - Description: Open Interest change (for derivatives markets)
    - Range: -0.5 to 0.5 (typically)
    - Note: 0.0 for spot markets

14. **`funding_rate`**
    - Formula: Direct funding rate from exchange
    - Description: Funding rate for perpetual contracts
    - Range: -0.01 to 0.01 (typically, per 8 hours)
    - Note: 0.0 for spot markets

#### 3.1.4 Market Regime (3 features)

15. **`regime_trend`**
    - Formula: Derived from EMA ratio and ADX
    - Description: Trend regime classification
    - Values: 1 = UP, -1 = DOWN, 0 = RANGE
    - Logic: UP if `ema_ratio > 1.0 AND ADX > 25`, DOWN if `ema_ratio < 1.0 AND ADX > 25`, else RANGE

16. **`regime_vol`**
    - Formula: Derived from ATR percentile
    - Description: Volatility regime classification
    - Values: 1 = HIGH, -1 = LOW, 0 = NORMAL
    - Logic: HIGH if `atr_percentile > 0.75`, LOW if `atr_percentile < 0.25`, else NORMAL

17. **`trend_strength`**
    - Formula: `ADX(14) / 100`
    - Description: Normalized ADX (trend strength indicator)
    - Range: 0.0 to 1.0
    - Interpretation: >0.25 = strong trend, <0.20 = weak trend

#### 3.1.5 Context (3 features)

18. **`timeframe_id`**
    - Formula: Mapping from timeframe string to integer
    - Description: Timeframe identifier for context
    - Values: 0=1m, 1=5m, 2=15m, 3=1h, 4=4h, 5=1d

19. **`session_id`**
    - Formula: Derived from UTC hour
    - Description: Trading session identifier
    - Values: 0=Asia (0-8 UTC), 1=London (8-14 UTC), 2=New York (14-21 UTC), 3=Overlap

20. **`symbol_group`**
    - Formula: Classification based on symbol base
    - Description: Symbol group for context-aware thresholds
    - Values: 0=BTC, 1=ETH, 2=Major Alt, 3=Alt

### 3.2 Feature Normalization

All features are normalized or scaled appropriately:
- **Percentile-based**: ATR percentile, volume ratios
- **Range normalization**: RSI (0-100 → 0-1), ADX (0-100 → 0-1)
- **Relative values**: Price distances normalized by price
- **Binary flags**: HH/HL, BOS (0 or 1)

### 3.3 Missing Data Handling

- NaN values filled with 0.0 after feature calculation
- Features requiring historical data (EMA, ATR) use forward-fill for initial periods
- Insufficient data (< 200 candles) results in feature extraction failure

---

## 4. Labeling Strategy

### 4.1 Methodology

The labeling process uses a **TP/SL-based approach** to create supervised learning labels:

#### 4.1.1 Label Definitions

- **HOLD (0)**: Price did not reach TP or SL within the horizon
- **BUY (1)**: TP was hit before SL (long position would be profitable)
- **SELL (2)**: TP was hit before SL (short position would be profitable)

#### 4.1.2 TP/SL Calculation

```
ATR = Average True Range (14 period)
TP_buy = entry_price + ATR * k_tp
SL_buy = entry_price - ATR * k_sl
TP_sell = entry_price - ATR * k_tp
SL_sell = entry_price + ATR * k_sl
```

**Default Parameters** (from settings):
- `k_sl`: 1.5 (Stop Loss multiplier)
- `k_tp`: 3.0 (Take Profit multiplier)
- `horizon`: Depends on timeframe (see TimeframeConfig)

#### 4.1.3 Horizon by Timeframe

| Timeframe | Horizon (candles) | Approximate Duration |
|-----------|-------------------|----------------------|
| 1m        | 60                | 1 hour               |
| 5m        | 24                | 2 hours              |
| 15m       | 16                | 4 hours              |
| 1h        | 12                | 12 hours             |
| 4h        | 6                 | 24 hours             |
| 1d        | 5                 | 5 days               |

### 4.2 Labeling Algorithm

For each candle at index `i`:

1. Calculate TP and SL levels for both BUY and SELL
2. Look ahead `horizon` candles
3. Check which level is hit first:
   - If `TP_buy` hit before `SL_buy` → Label = BUY (1)
   - If `TP_sell` hit before `SL_sell` → Label = SELL (2)
   - If neither or both hit simultaneously → Label = HOLD (0)

### 4.3 Extended Labeling

Extended labeling adds additional metrics for hybrid models:

- **`expected_move`**: Percentage movement to TP (if label is BUY/SELL)
- **`risk_level`**: ATR percentile (0-1 scale)
- **`mfe`**: Maximum Favorable Excursion (%)
- **`mae`**: Maximum Adverse Excursion (%)
- **`actual_pnl`**: Realized P&L if TP/SL was hit
- **`outcome`**: "tp", "sl", "hold", or "expired"

### 4.4 Label Distribution

Typical distribution (varies by market conditions):
- **HOLD**: 60-70%
- **BUY**: 15-20%
- **SELL**: 15-20%

This imbalance requires class balancing strategies during training.

---

## 5. Training Process

### 5.1 Data Collection

**Sources**:
- Binance (spot, futures)
- Bybit (spot, USDT-M, COIN-M)
- OKX (spot, futures)

**Parameters**:
- **Period**: 365 days (configurable)
- **Symbols**: 20+ major pairs (BTC, ETH, and top alts)
- **Timeframe**: 1h (primary), support for others
- **Market Type**: Spot or derivatives (USDT-M, COIN-M)

**Data Requirements**:
- Minimum 200 candles per symbol for feature calculation
- OHLCV data (Open, High, Low, Close, Volume)
- Optional: Open Interest, Funding Rate (for derivatives)

### 5.2 Data Preprocessing

#### 5.2.1 Data Cleaning

**Location**: [`src/data/preprocessors/cleaner.py`](src/data/preprocessors/cleaner.py)

- **Gap Detection**: Identifies missing candles
- **Spike Detection**: Identifies price anomalies
- **Zero Volume Filter**: Removes candles with zero volume
- **OHLC Consistency**: Validates OHLC relationships (High >= Low, etc.)

#### 5.2.2 Multi-Exchange Normalization

- Handles exchange-specific data inconsistencies
- Normalizes symbol names (e.g., "BTC/USDT" vs "BTCUSDT")
- Aligns timestamps across exchanges

### 5.3 Class Balancing

**Location**: [`src/strategy/ml_engine/balancing.py`](src/strategy/ml_engine/balancing.py)

**Strategies Available**:
1. **SMOTE**: Synthetic Minority Oversampling Technique
2. **ADASYN**: Adaptive Synthetic Sampling
3. **SMOTETomek**: SMOTE + Tomek links removal
4. **Random Over/Under Sampling**: Simple oversampling/undersampling
5. **Adaptive**: Automatically selects best strategy based on class distribution

**Default**: Adaptive strategy selection

**Class Weights** (if using weighted loss):
- HOLD: 0.8 (lower penalty for misclassification)
- BUY: 1.2 (higher penalty)
- SELL: 1.2 (higher penalty)

### 5.4 Model Training

#### 5.4.1 Time-Based Split

```
Total Data: 100%
├── Train: 60% (oldest data)
├── Validation: 20% (middle)
└── Test: 20% (newest data)
```

**Important**: No shuffling to preserve temporal order and avoid look-ahead bias.

#### 5.4.2 Training Parameters

**RandomForest**:
```python
{
    "n_estimators": 100,
    "max_depth": 10,
    "min_samples_split": 5,
    "min_samples_leaf": 2,
    "class_weight": "balanced",
    "random_state": 42,
    "n_jobs": -1
}
```

**LightGBM**:
```python
{
    "objective": "multiclass",
    "num_class": 3,
    "num_leaves": 31,
    "learning_rate": 0.05,
    "lambda_l1": 0.01,
    "lambda_l2": 0.01,
    "feature_fraction": 0.8,
    "bagging_fraction": 0.8,
    "bagging_freq": 5,
    "min_data_in_leaf": 20,
    "max_depth": -1,
    "random_state": 42
}
```

#### 5.4.3 Regularization

- **L1 Regularization**: `lambda_l1 = 0.01` (feature selection)
- **L2 Regularization**: `lambda_l2 = 0.01` (weight decay)
- **Early Stopping**: 50 rounds without improvement (LightGBM)

### 5.5 Training Metrics

**Classification Metrics** (per class):

- **Accuracy**: Overall classification accuracy
- **Precision**: `TP / (TP + FP)` for each class
- **Recall**: `TP / (TP + FN)` for each class
- **F1 Score**: `2 * (Precision * Recall) / (Precision + Recall)`
- **ROC-AUC**: One-vs-Rest AUC (if available)

**Example Output**:
```
Accuracy:        0.623
Precision BUY:  0.587
Recall BUY:     0.654
F1 BUY:         0.619
Precision SELL: 0.601
Recall SELL:    0.612
F1 SELL:        0.606
ROC-AUC (OVR):  0.712
```

**Feature Importance**:
- Available for RandomForest (`feature_importances_`)
- Available for LightGBM (`feature_importance()`)

### 5.6 Model Versioning

**Format**: `{model_type}_v{timestamp}.joblib`

**Example**: `random_forest_v20251230_132407.joblib`

**Metadata Stored**:
- Model type
- Version string
- Training configuration
- Class weights used
- Regularization parameters

---

## 6. Inference Pipeline

### 6.1 Prediction Flow

**Step-by-step process**:

1. **Data Loading**: Fetch OHLCV data for symbol/timeframe
2. **Feature Extraction**: Build 18 features using `FeatureBuilder`
3. **ML Prediction**: Get probability distribution `[P(HOLD), P(BUY), P(SELL)]`
4. **Raw Confidence**: Calculate `max(P(BUY), P(SELL))`
5. **Confidence Adjustment**: Apply regime/volatility multipliers and calibration
6. **Threshold Lookup**: Get context-aware threshold from `ThresholdManager`
7. **Decision**: 
   - If `adjusted_confidence >= threshold` → Signal = direction (BUY/SELL)
   - Else → Signal = HOLD or NO_TRADE

### 6.2 Code Example

```python
from src.strategy.ml_engine.model import load_model
from src.strategy.ml_engine.features import FeatureBuilder

# Load model
model = load_model("models/random_forest_v20251230_132407.joblib")

# Build features
builder = FeatureBuilder()
snapshot = builder.build_snapshot(df, symbol="BTC/USDT", timeframe="1h")

# Make prediction
decision = model.predict_decision(
    features=snapshot.to_array(),
    symbol="BTC/USDT",
    timeframe="1h",
    regime_trend=1,  # UP
    regime_volatility=0,  # NORMAL
    symbol_group=0,  # BTC
    use_adaptive=True
)

# Check result
print(f"Direction: {decision.direction}")
print(f"Confidence: {decision.confidence:.2%}")
print(f"Adjusted: {decision.adjusted_confidence:.2%}")
print(f"Threshold: {decision.threshold_used:.2%}")
print(f"Decision Score: {decision.decision_score:.3f}")
```

### 6.3 Adaptive Thresholds

**Base Thresholds by Symbol Group**:
- BTC: 0.47
- ETH: 0.49
- Major Alt: 0.52
- Alt: 0.56

**Adjustments**:

| Factor | UP | DOWN | RANGE | HIGH | NORMAL | LOW |
|--------|----|----|-------|-----|--------|-----|
| Trend  | -0.03 | -0.03 | +0.05 | - | - | - |
| Volatility | - | - | - | +0.05 | 0.0 | -0.02 |
| Timeframe | 1m: +0.08, 5m: +0.05, 15m: +0.02, 1h: 0.0, 4h: -0.02, 1d: -0.03 |

**Final Threshold Calculation**:
```
threshold = base + trend_adj + vol_adj + tf_adj
threshold = max(0.40, min(0.75, threshold))
```

### 6.4 Confidence Adjustment

**Factors**:

1. **Regime Multiplier**: Based on historical win rate in current regime
   - If win_rate > expected → multiplier > 1.0
   - If win_rate < expected → multiplier < 1.0

2. **Volatility Multiplier**: 
   - High volatility → multiplier < 1.0 (reduce confidence)
   - Low volatility → multiplier > 1.0 (increase confidence)

3. **Calibration Offset**: 
   - If model is overconfident → negative offset
   - If model is underconfident → positive offset

**Formula**:
```
adjusted_confidence = raw_confidence * regime_mult * vol_mult + calibration_offset
adjusted_confidence = max(0.0, min(1.0, adjusted_confidence))
```

### 6.5 Decision Score

**Calculation**:
```
decision_score = adjusted_confidence - threshold
```

**Interpretation**:
- `decision_score > 0`: Signal is valid (trade)
- `decision_score <= 0`: Signal is invalid (no trade)

---

## 7. Backtesting & Validation

### 7.1 Backtesting Framework

**Location**: [`src/backtesting/backtest.py`](src/backtesting/backtest.py)

#### 7.1.1 Walk-Forward Validation

**Rolling Window**:
- Train on window of N days
- Test on next M days
- Slide window forward

**Expanding Window**:
- Train on all data up to point T
- Test on next M days
- Expand training set

#### 7.1.2 Cost Modeling

**CostModel** includes:
- **Commission**: 0.04% per side (taker)
- **Slippage**: 0.02%
- **Spread**: 0.01% (half-spread)
- **Funding Rate**: 0.01% per 8 hours (for perpetuals)

**Total Round-Trip Cost**: ~0.14% (entry + exit)

### 7.2 Backtest Metrics

#### 7.2.1 Core Metrics

- **Win Rate**: `wins / total_trades`
- **Expectancy**: Average net P&L per trade
- **Profit Factor**: `total_wins / abs(total_losses)`
- **Sharpe Ratio**: Risk-adjusted returns
- **Sortino Ratio**: Downside risk-adjusted returns
- **Max Drawdown**: Maximum peak-to-trough decline

#### 7.2.2 Breakdown Metrics

Performance broken down by:
- **Timeframe**: 1h, 4h, 1d, etc.
- **Regime**: UP, DOWN, RANGE
- **Volatility**: HIGH, NORMAL, LOW
- **Symbol Group**: BTC, ETH, Major Alt, Alt
- **Exchange**: Binance, Bybit, OKX

### 7.3 Stability Metrics

**Rolling Expectancy**: 
- Calculated over rolling window (default: 50 trades)
- Tracks performance consistency

**Performance Decay**:
- Measures how performance changes over time
- Indicates model drift

**Win/Loss Streaks**:
- Maximum consecutive wins/losses
- Distribution of streak lengths

**Returns Volatility**:
- Standard deviation of returns
- Downside volatility (only negative returns)

---

## 8. Production Deployment

### 8.1 Model Serving

**Model Loading**:
```python
from src.strategy.ml_engine.model import load_model

model = load_model("models/random_forest_v20251230_132407.joblib")
```

**Health Checks**:
- Model file exists
- Model is loaded and fitted
- Feature count matches (18 features)

### 8.2 Signal Generation

**Location**: [`src/app/services/manual_scan.py`](src/app/services/manual_scan.py)

**Process**:
1. Fetch top N instruments by volume/rank
2. For each instrument:
   - Load OHLCV data
   - Build features
   - Run ML prediction
   - Validate signal (regime, volatility filters)
3. Return list of valid signals

**Parallelization**: Uses `asyncio` for concurrent processing

**Progress Tracking**: Callback function updates progress (e.g., "25/50")

### 8.3 Signal Validation

**Location**: [`src/signals/validator/signal_validator.py`](src/signals/validator/signal_validator.py)

**Filters**:
1. **Regime Filter**: Reject signals in RANGE regime (if enabled)
2. **Volatility Filter**: Reject if ATR percentile > 75% (too volatile)
3. **Confidence Threshold**: Must meet adaptive threshold
4. **Risk/Reward Ratio**: Must meet minimum R:R (default: 1:2)

### 8.4 Monitoring

**Prometheus Metrics**:
- `signal_count_total`: Total signals generated
- `signal_count_by_direction`: Signals by direction (BUY/SELL/HOLD)
- `signal_confidence_histogram`: Confidence distribution
- `signal_win_rate`: Historical win rate
- `model_inference_latency`: Time to make prediction
- `data_quality_score`: Quality of input data

**Outcome Tracking**:
- Tracks signal outcomes (TP/SL/expired)
- Updates calibration data
- Calculates win rates by context

**Alerting**:
- Low win rate (< 50%)
- High rejection rate (> 80%)
- Model drift detected
- Data quality issues

---

## 9. Limitations and Risks

### 9.1 Technical Limitations

1. **Data Dependency**: Model quality depends on exchange data quality
2. **Feature Limitations**: Only technical analysis features (no news, sentiment)
3. **Latency**: Feature calculation adds latency (typically < 100ms per symbol)
4. **Historical Bias**: Model trained on historical data may not generalize to new market conditions
5. **Walk-Forward Limitations**: Assumes past patterns will continue

### 9.2 Risks

1. **Overfitting**: Model may memorize training data patterns
   - **Mitigation**: Regularization, early stopping, walk-forward validation

2. **Market Regime Changes**: Model may perform poorly in new regimes
   - **Mitigation**: Adaptive thresholds, regular retraining, regime detection

3. **Data Quality Issues**: Bad data leads to bad predictions
   - **Mitigation**: Data quality checks, multi-exchange validation

4. **Model Drift**: Performance degrades over time
   - **Mitigation**: Outcome tracking, performance monitoring, scheduled retraining

### 9.3 Recommendations

1. **Regular Retraining**: Weekly or bi-weekly retraining recommended
2. **Monitor Metrics**: Track win rate, expectancy, and other metrics in production
3. **A/B Testing**: Test new models on subset of signals before full deployment
4. **Expand Feature Set**: Consider adding:
   - On-chain metrics
   - Sentiment analysis
   - Cross-market correlations
   - Order book depth

5. **Risk Management**: 
   - Never risk more than 1-2% per trade
   - Use stop losses (already in model)
   - Diversify across symbols and timeframes

---

## 10. Technical Details

### 10.1 Model Implementations

#### 10.1.1 MLModel (Base)

**File**: [`src/strategy/ml_engine/model.py`](src/strategy/ml_engine/model.py)

Main class wrapping sklearn/LightGBM models with:
- Adaptive threshold integration
- Confidence adjustment
- Decision logging
- Model versioning

#### 10.1.2 HybridMLModel

**File**: [`src/strategy/ml_engine/hybrid_model.py`](src/strategy/ml_engine/hybrid_model.py)

Combines:
- **Classifier**: Predicts direction (BUY/SELL/HOLD)
- **Regressor**: Predicts expected move percentage

Output includes both direction and expected movement.

#### 10.1.3 AdaptiveEnsemble

**File**: [`src/strategy/ml_engine/ensemble.py`](src/strategy/ml_engine/ensemble.py)

Ensemble of multiple models with:
- Regime-aware weights
- Stacking with meta-learner
- Adaptive weight adjustment

#### 10.1.4 Deep Learning Models (Optional)

**File**: [`src/strategy/ml_engine/deep_models.py`](src/strategy/ml_engine/deep_models.py)

- **LSTMClassifier**: Bidirectional LSTM with attention
- **TransformerClassifier**: Transformer encoder

**Note**: Requires PyTorch, not used in production currently.

### 10.2 Configuration

#### 10.2.1 Constants

**File**: [`src/config/constants.py`](src/config/constants.py)

- Feature names (18 features)
- Timeframe mappings
- Symbol groups
- Trading sessions

#### 10.2.2 Settings

**File**: [`src/config/settings.py`](src/config/settings.py)

- Model path
- Default confidence threshold
- TP/SL multipliers (k_tp, k_sl)
- Backtest cost parameters
- Threshold config path

### 10.3 Model Versioning

**Format**: `{model_type}_v{YYYYMMDD_HHMMSS}.joblib`

**Storage**: `models/` directory

**Metadata**:
```python
{
    "model": <sklearn/LightGBM model>,
    "model_type": "random_forest" | "lightgbm",
    "version": "v20251230_132407",
    "config": ModelConfig,
    "class_weights": {0: 0.8, 1: 1.2, 2: 1.2}
}
```

### 10.4 Code Examples

#### 10.4.1 Training a Model

```python
from src.strategy.ml_engine import train_model
import numpy as np

# X: features (N x 18)
# y: labels (N,)
model, result = train_model(
    X=X,
    y=y,
    model_type="random_forest",
    save_path="models/"
)

print(f"Accuracy: {result.metrics.accuracy:.3f}")
print(f"Model saved: {result.artifact_path}")
```

#### 10.4.2 Making Predictions

```python
from src.strategy.ml_engine.model import load_model
from src.strategy.ml_engine.features import FeatureBuilder

# Load model
model = load_model("models/random_forest_v20251230_132407.joblib")

# Build features
builder = FeatureBuilder()
features = builder.build_snapshot(df, "BTC/USDT", "1h")

# Predict
decision = model.predict_decision(
    features=features.to_array(),
    symbol="BTC/USDT",
    timeframe="1h",
    regime_trend=1,
    regime_volatility=0,
    symbol_group=0,
    use_adaptive=True
)

if decision.should_trade():
    print(f"Signal: {decision.direction.value}")
    print(f"Confidence: {decision.adjusted_confidence:.2%}")
```

#### 10.4.3 Running Backtest

```python
from src.backtesting.backtest import run_backtest
from src.backtesting.cost_model import CostModel

cost_model = CostModel(
    commission_pct=0.04,
    slippage_pct=0.02,
    spread_pct=0.01
)

result = run_backtest(
    signals=signals,
    candles=candles,
    cost_model=cost_model
)

print(f"Win Rate: {result.winrate:.2%}")
print(f"Expectancy: {result.expectancy:.4f}")
print(f"Profit Factor: {result.profit_factor:.2f}")
```

---

## 11. Appendix

### 11.1 File Structure

```
src/
├── strategy/
│   └── ml_engine/
│       ├── model.py              # Main MLModel class
│       ├── features.py           # FeatureBuilder
│       ├── threshold_manager.py  # Adaptive thresholds
│       ├── confidence_adjuster.py # Confidence adjustment
│       ├── balancing.py          # Class balancing
│       ├── hybrid_model.py       # Hybrid model
│       ├── ensemble.py           # Ensemble models
│       └── deep_models.py        # Deep learning (optional)
├── backtesting/
│   ├── labeling.py               # Labeling strategy
│   ├── backtest.py               # Backtesting framework
│   └── metrics.py                # Metrics calculation
└── app/
    └── train.py                  # Training script
```

### 11.2 Key Dependencies

- **scikit-learn**: RandomForest classifier
- **lightgbm**: LightGBM classifier (optional)
- **pandas**: Data manipulation
- **numpy**: Numerical operations
- **joblib**: Model serialization

### 11.3 References

- [ML Architecture Documentation](ml_architecture.md)
- [Backtesting Documentation](backtesting.md)
- [Feature Engineering Documentation](features.md)

---

**Document Version**: 1.0  
**Last Updated**: 2025-12-31  
**Author**: Crypto Signal Bot Development Team




