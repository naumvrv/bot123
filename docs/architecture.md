# Архитектура Crypto Signal Bot

## Обзор

Бот построен как **модульный монолит** с чётким разделением ответственности между слоями.

## Слои системы

```
┌─────────────────────────────────────────────────────────┐
│                    Delivery Layer                        │
│                  (Telegram Bot UI)                       │
└─────────────────────────┬───────────────────────────────┘
                          │
┌─────────────────────────┼───────────────────────────────┐
│                    App Layer                             │
│           (Scheduler, Scanner, Notifier)                 │
└─────────────────────────┬───────────────────────────────┘
                          │
┌─────────────────────────┼───────────────────────────────┐
│                  Domain Layer                            │
│    (Signals, Strategy, Analysis, Backtesting)           │
└─────────────────────────┬───────────────────────────────┘
                          │
┌─────────────────────────┼───────────────────────────────┐
│                 Infrastructure Layer                     │
│         (Data Collectors, Storage, Config)              │
└─────────────────────────────────────────────────────────┘
```

## Компоненты

### 1. Config (`src/config/`)

- `settings.py` — загрузка конфигурации из `.env`
- `constants.py` — константы и enum'ы
- `logging.py` — настройка loguru

### 2. Data (`src/data/`)

#### Collectors (`src/data/collectors/`)
- `base.py` — абстрактный коллектор
- `binance.py`, `bybit.py`, `okx.py` — реализации для бирж
- `factory.py` — фабрика коллекторов
- `instrument_selector.py` — отбор инструментов (Liquidity/Volatility)

#### Preprocessors (`src/data/preprocessors/`)
- `cleaner.py` — очистка и нормализация данных

### 3. Analysis (`src/analysis/`)

#### Indicators (`src/analysis/indicators/`)
- `core.py` — EMA, ATR, RSI, ADX, VWAP, Volume MA

#### Regime Detector (`src/analysis/regime_detector/`)
- `detector.py` — определение Trend/Range, High/Low Vol

### 4. Strategy (`src/strategy/`)

#### ML Engine (`src/strategy/ml_engine/`)
- `features.py` — FeatureBuilder, FeaturesSnapshot
- `model.py` — MLModel (LightGBM, RandomForest)

#### Rule Engine (`src/strategy/rule_engine/`)
- Пост-ML фильтры (делегировано в SignalValidator)

### 5. Signals (`src/signals/`)

#### Generator (`src/signals/generator/`)
- `signal_generator.py` — генерация Entry/SL/TP/RR/Reason

#### Validator (`src/signals/validator/`)
- `signal_validator.py` — валидация, дедуп, lifecycle

### 6. Backtesting (`src/backtesting/`)

- `labeling.py` — лейблинг через ATR TP/SL
- `backtest.py` — симуляция сделок
- `metrics.py` — метрики качества
- `walk_forward.py` — time-series split

### 7. Storage (`src/storage/`)

- `models.py` — SQLAlchemy модели
- `database.py` — подключение к PostgreSQL
- `repositories/` — репозитории для CRUD

### 8. Delivery (`src/delivery/`)

#### Telegram (`src/delivery/telegram/`)
- `bot.py` — инициализация бота
- `handlers.py` — обработчики команд и callback'ов
- `keyboards.py` — inline клавиатуры
- `formatters.py` — форматирование сообщений
- `scan_service.py` — сервис сканирования

### 9. App (`src/app/`)

- `main.py` — точка входа
- `scheduler.py` — планировщик задач
- `scanner.py` — сканер рынка
- `notifier.py` — push-уведомления
- `train.py` — обучение модели

## Поток данных

```
User Request → Telegram Handler
                    ↓
              User Settings (DB)
                    ↓
              Market Scanner
                    ↓
    ┌───────────────┴───────────────┐
    ↓                               ↓
CCXT Collector            Instrument Selector
    ↓                               ↓
OHLCV Data ←────────────────────────┘
    ↓
Feature Builder
    ↓
ML Inference → Decision (BUY/SELL/HOLD)
    ↓
Signal Generator → Entry/SL/TP/RR
    ↓
Signal Validator → Post-ML Filters
    ↓
    ├── Signal (DB)
    └── Notifier → User (Telegram)
```

## Контракты (Dataclasses)

### FeaturesSnapshot
20 фичей строго по ТЗ для ML модели.

### SignalCandidate
Кандидат на сигнал до валидации.

### MLDecision
Результат инференса: direction, confidence, probabilities.

### Regime
Состояние рынка: trend (UP/DOWN/RANGE), volatility (HIGH/LOW/NORMAL).

## Принципы

1. **Чистые функции** — без inplace, без side effects
2. **Явные контракты** — dataclass для входа/выхода
3. **Конфигурация** — все пороги через Settings
4. **Логирование** — структурные логи по компонентам
5. **Type hints** — везде обязательны

