# ML Architecture

## Обзор

Crypto Signal Bot использует многоуровневую ML архитектуру для генерации торговых сигналов.

## Компоненты

### 1. Feature Engineering (`src/strategy/ml_engine/features.py`)

**Группы фичей:**

| Группа | Фичи | Описание |
|--------|------|----------|
| Trend & Structure | EMA ratio, slopes, HH/HL, BOS | Определение тренда |
| Momentum | RSI normalized | Momentum индикаторы |
| Volatility | ATR normalized, percentile | Волатильность |
| Volume | Volume ratio, delta | Анализ объёмов |
| Regime | Trend direction, volatility level | Режим рынка |

### 2. Labeling (`src/backtesting/labeling.py`)

Метки для supervised learning:

- **0 (HOLD)**: Цена не достигла TP или SL
- **1 (BUY)**: TP достигнут раньше SL при лонге
- **2 (SELL)**: TP достигнут раньше SL при шорте

Параметры:
- `k_sl`: множитель ATR для Stop Loss
- `k_tp`: множитель ATR для Take Profit
- `horizon`: максимальное количество свечей

### 3. Балансировка классов (`src/strategy/ml_engine/balancing.py`)

Стратегии:
- SMOTE
- ADASYN
- SMOTETomek
- Random Over/Under Sampling
- Adaptive (автовыбор)

### 4. AutoML (`src/strategy/ml_engine/automl.py`)

Использует Optuna для:
- Выбора моделей в ансамбле
- Оптимизации гиперпараметров
- Подбора весов ансамбля

### 5. Adaptive Ensemble (`src/strategy/ml_engine/ensemble.py`)

Архитектура:
```
Level 0: [LightGBM] [XGBoost] [CatBoost] [RandomForest]
              ↓          ↓         ↓           ↓
Level 1:            [Meta-Learner (Stacking)]
              ↓
         [Final Prediction]
```

Особенности:
- Regime-aware weights
- Stacking с meta-learner
- Адаптивные веса по режиму рынка

### 6. Deep Learning (optional) (`src/strategy/ml_engine/deep_models.py`)

- **LSTMClassifier**: Bidirectional LSTM с attention
- **TransformerClassifier**: Transformer encoder

### 7. Confidence Calibration (`src/strategy/ml_engine/calibration.py`)

Методы:
- Isotonic Regression
- Platt Scaling
- Temperature Scaling

### 8. Online Learning (`src/strategy/ml_engine/online_learning.py`)

Инкрементальное обучение на реальных результатах:
- Буферизация feedback
- Partial fit для поддерживающих моделей
- Drift detection

## Pipeline

```
Data Collection → Feature Engineering → Balancing → AutoML → Training
                                                        ↓
Inference ← Calibration ← Ensemble Prediction ← Model Loading
    ↓
Signal Generation → Validation → Notification
```

## Метрики

### Training Metrics
- Accuracy, Precision, Recall, F1 (по классам)
- Cross-validation scores
- Feature importance

### Production Metrics (Prometheus)
- Signal count by direction
- Confidence distribution
- Inference latency
- Model accuracy (live)

## Рекомендации

1. **Данные**: Минимум 1 год истории, 20+ символов
2. **Балансировка**: Используйте adaptive для автовыбора
3. **Валидация**: Walk-forward, time-based split
4. **Retrain**: Еженедельно или при обнаружении drift





