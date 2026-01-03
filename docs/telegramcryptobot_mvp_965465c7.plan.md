---
name: TelegramCryptoBot_MVP
overview: "Детальный план реализации публичного Telegram-бота для крипто-аналитики и сигналов BUY/SELL/HOLD по ТЗ v1: сбор данных через ccxt, расчёт индикаторов/режимов, ML (LightGBM) как decision-maker, бэктест/лейблинг, хранение и push-алерты + ручной скан."
todos:
  - id: bootstrap-structure
    content: Инициализировать проект (Poetry + in-project .venv), создать каркас директорий src/… tests/ docs/ и базовый конфиг/логирование.
    status: pending
  - id: storage-layer
    content: Спроектировать схему БД и реализовать SQLAlchemy модели + Alembic миграции + репозитории для users/settings/subscriptions/candles/signals.
    status: pending
    dependencies:
      - bootstrap-structure
  - id: telegram-ux
    content: "Реализовать Telegram UI: /start, главное меню, настройки, подписки, ручной /scan (пока без реального сканера)."
    status: pending
    dependencies:
      - storage-layer
  - id: data-collectors
    content: Реализовать ccxt collectors для OHLCV + (OI/funding/ticker spread где доступно), с обработкой rate limit/ошибок и записью в БД.
    status: pending
    dependencies:
      - storage-layer
  - id: features-indicators
    content: Реализовать индикаторы и feature builder строго по ТЗ + unit-тесты.
    status: pending
    dependencies:
      - data-collectors
  - id: regime-detector
    content: Реализовать market regime detector (EMA/ADX/ATR percentile) и интегрировать в фичи.
    status: pending
    dependencies:
      - features-indicators
  - id: labeling-backtest
    content: Реализовать labeling TP/SL через ATR и каркас backtest + метрики + walk-forward разбиение.
    status: pending
    dependencies:
      - features-indicators
  - id: ml-train-infer
    content: "Реализовать ML pipeline: train RandomForest baseline и LightGBM multiclass, time-based split, сохранение версии, inference API."
    status: pending
    dependencies:
      - labeling-backtest
  - id: signal-lifecycle
    content: Реализовать генерацию сигнала (entry/SL/TP/RR/reason), валидацию, дедуп, события NEW/UPDATED/CANCELLED.
    status: pending
    dependencies:
      - ml-train-infer
      - regime-detector
  - id: scheduler-push-alerts
    content: "Реализовать 24/7 scheduler: периодический скан по TF, fan-out по подпискам, анти-спам и push-уведомления."
    status: pending
    dependencies:
      - signal-lifecycle
      - telegram-ux
---

# План реализации Telegram крипто-бота (ТЗ v1)

## 0) Рамки MVP (фиксируем, чтобы не расползлось)

- **Назначение**: анализ рынка 24/7, выдача рекомендаций **BUY/SELL/HOLD** с **confidence (0–100%)**, режим рынка, риск/параметры входа/SL/TP, уведомления.
- **Биржи**: Binance / Bybit / OKX через **ccxt**.
- **Рынки**: Spot + Futures (USDT-M, Coin-M, Perpetual), где доступно.
- **Уведомления (по ответу пользователя)**: **и push-алерты, и по запросу**.
- **Пользователи (по ответу пользователя)**: **публичный бот** — любой пользователь, свои настройки, свои подписки.
- **Запреты**: бот не торгует, не хранит ключи, использует только публичные данные.

## 1) Архитектура: слои и контракты (модульный монолит)

### 1.1 Принципы

- **Разделение ответственности**: сбор данных ≠ фичи ≠ ML ≠ стратегия ≠ Telegram.
- **Чистые функции** для преобразований данных (без `inplace`, без chained indexing).
- **Явные контракты**: вход/выход — примитивы и `@dataclass`.
- **Параметры** (thresholds, k_sl/k_tp, N, min_rr, режимы частоты) — только через конфиг/константы.

### 1.2 Предлагаемая структура репозитория (из ТЗ + нужное для Telegram)

- [`src/config/`](src/config/): загрузка env, константы, маппинги (таймфрейм→horizon N, частота→периоды).
- [`src/data/collectors/`](src/data/collectors/): ccxt-клиенты, получение OHLCV/OI/funding, тикер bid/ask.
- [`src/data/preprocessors/`](src/data/preprocessors/): чистка, выравнивание, ресемплинг (если нужно).
- [`src/analysis/indicators/`](src/analysis/indicators/): EMA/ATR/RSI/ADX/VWAP/VolumeMA (с unit-тестами).
- [`src/analysis/regime_detector/`](src/analysis/regime_detector/): Trend/Range, High/Low vol (EMA200/ADX/ATR percentile).
- [`src/strategy/rule_engine/`](src/strategy/rule_engine/): пост-ML фильтры (regime filter, min_rr, volatility filter).
- [`src/strategy/ml_engine/`](src/strategy/ml_engine/): feature builder, модель, инференс, калибровка confidence.
- [`src/signals/generator/`](src/signals/generator/): сборка `Signal` (entry zone, SL, TP1-3, RR, reason).
- [`src/signals/validator/`](src/signals/validator/): дедуп, жизненный цикл сигнала, отмена/обновление.
- [`src/storage/`](src/storage/): SQLAlchemy модели, репозитории, Alembic миграции.
- [`src/backtesting/`](src/backtesting/): labeling TP/SL через ATR, walk-forward, метрики.
- [`src/delivery/telegram/`](src/delivery/telegram/): UI/кнопки/handlers, форматирование сообщений.
- [`src/app/`](src/app/): композиция (DI вручную), запуск воркеров + Telegram.
- [`tests/`](tests/): unit-тесты индикаторов/фич/лейблинга.
- [`docs/`](docs/): вся документация/отчёты (по твоему правилу).

### 1.3 Ключевые доменные модели (dataclass)

- `UserSettings`: exchange, market_type, mode(liquidity/volatility/auto), timeframes[], frequency_profile, thresholds(confidence/min_rr), timezone(display).
- `InstrumentSelection`: список символов на сканирование (кэш + TTL).
- `FeaturesSnapshot`: все фичи строго по ТЗ.
- `Regime`: тренд/диапазон + high/low vol.
- `MLDecision`: probabilities(BUY/SELL/HOLD), decision, confidence, model_version.
- `Signal`: поля из ТЗ (Symbol, Market type, TF, Direction, EntryZone, SL, TP1-3, RR, Confidence, Regime, Timestamp, Reason).
- `SignalEvent`: NEW / CANCELLED / UPDATED, причина напоминающая человеку.

## 2) Поток данных end-to-end (24/7)

```mermaid
flowchart TD
  UserTG[UserTelegram] -->|ButtonsOrCommands| TGBot[TGHandlers]
  TGBot -->|ReadWrite| DB[(Postgres)]

  Scheduler[AsyncScheduler] --> Scanner[MarketScanner]
  Scanner --> Collect[CCXTCollectors]
  Collect --> Store[StoreMarketData]
  Store --> DB

  Scanner --> Features[FeatureBuilder]
  Features --> RegimeDet[RegimeDetector]
  RegimeDet --> MLEngine[MLInference]
  MLEngine --> PostFilter[PostMLFilters]
  PostFilter --> SignalGen[SignalGenerator]
  SignalGen --> SignalVal[SignalValidator]
  SignalVal --> DB

  SignalVal --> Notifier[UserNotifier]
  Notifier -->|PushAlerts| UserTG

  TGBot -->|OnDemandScan| Scanner
```



- **Сканер** считает «сырые результаты» по рынку (features + probabilities + candidate signal), а затем **применяет пользовательские фильтры** (threshold/min_rr/режимы) на этапе fan-out.
- Это важно для публичного бота: 1 расчёт на свечу → много пользователей.

## 3) Telegram UX: команды, кнопки, сценарии

### 3.1 Команды (минимальный набор)

- `/start` — регистрация пользователя (создать запись), показать главное меню.
- `/menu` — главное меню.
- `/scan` — «сканировать сейчас» (по текущим настройкам).
- `/settings` — настройки.
- `/help` — справка + дисклеймер.

### 3.2 Главное меню (inline keyboard)

Сообщение: краткий статус (биржа/рынок/TF/режим/подписки/последний скан) + кнопки:

- **Сканировать сейчас**
- **Подписки**
- **Настройки**
- **Последние сигналы**
- **Статистика**
- **Помощь**

### 3.3 Экран «Настройки» (вложенные меню)

Кнопки:

- **Биржа** → Binance / Bybit / OKX
- **Рынок** → Spot / USDT-M / Coin-M
- **Режим отбора** → Liquidity / Volatility / Auto
- **Таймфреймы** → мультивыбор (1m/5m/15m/1h/4h/1d) + «Сохранить»
- **Частота** → Редко / Умеренно / Часто
- **Фильтры** →
- Confidence threshold (пресеты 0.55/0.60/0.65/0.70)
- min_rr (пресеты 1.5/2.0/2.5/3.0)
- Regime filter (ON/OFF, но по умолчанию ON как в ТЗ post-filter)
- **Назад**

Правило UX: после изменения параметра — **подтверждение** + «Назад в Настройки».

### 3.4 Экран «Подписки»

Цель: управлять тем, на что приходят push-алерты.

- **Список инструментов** формируется как:
- Авто-лист (Top N по режиму Liquidity/Volatility)
- + ручной Watchlist пользователя (добавить/удалить символ)

Кнопки:

- **Авто-подписка: ON/OFF** (если ON — пользователь принимает текущий TopN лист)
- **Выбрать TopN** (10/25/50)
- **Watchlist** →
- Добавить символ (ввод текстом: `BTC/USDT` или `BTCUSDT`)
- Удалить символ (кнопки со страницами)
- **Какие TF слать** (наследовать из настроек или отдельное правило)
- **Назад**

### 3.5 Экран «Сканировать сейчас»

- Бот отвечает прогресс-сообщением: «Сканирую X инструментов, TF: …, биржа: …».
- Результат:
- Сводка: сколько BUY/SELL/HOLD
- Топ-5 по confidence (или по RR при равном)
- Кнопки: «Показать ещё», «Показать по TF», «В меню»

### 3.6 Формат push-алертов

События:

- **Новый сигнал** (NEW)
- **Отмена** (CANCELLED)
- **Обновление** (UPDATED: SL/TP корректировка)

Формат сообщения (коротко + кнопки):

- Заголовок: `BTCUSDT | 1h | BUY | conf 73% | RR 1:3`
- Entry zone, SL, TP1-3
- Regime
- Reason (как в ТЗ: тренд/откат/объём/режим)
- Timestamp (UTC + отображение в локали пользователя)

Кнопки под сигналом:

- **Подробнее** (показать feature snapshot сокращённо)
- **Отключить этот символ**
- **Отключить этот TF**
- **В настройки**

### 3.7 Состояния и защита от спама

- Дедуп: не слать одинаковый сигнал повторно, если не изменились параметры.
- Rate-limit на пользователя: максимум K уведомлений в минуту (константа).
- Очередь отправки: если Telegram API ограничивает — ретраи с backoff.

## 4) Инструменты и режимы отбора (Liquidity/Volatility/Auto)

### 4.1 Liquidity Mode (основной)

Скоринг инструмента (константы/веса в конфиге):

- объём (volume)
- open interest (для futures/perp)
- спред (bid/ask из ticker)

Результат: TopN символов для сканирования.

### 4.2 Volatility Mode (дополнительный)

Скоринг:

- ATR percentile
- % движения цены за окно (конфиг)

### 4.3 Auto

- На высоких TF (4h/1d) приоритет Liquidity.
- На низких TF (1m/5m/15m) допускаем Volatility, но с усиленным фильтром regime + confidence.

## 5) Data ingestion (ccxt) и кэширование

### 5.1 Что собираем (по ТЗ)

- OHLCV (обязательно)
- Open Interest (где доступно)
- Funding Rate (где доступно)
- Bid/Ask (для спреда)

### 5.2 Стратегия загрузки

- История: `fetch_ohlcv` пачками, с сохранением в БД.
- Инкремент: на каждом цикле сканера догружаем последние свечи.
- Нормализация: единый формат времени (UTC), единый формат символов.

### 5.3 Обработка ошибок

- network errors → retry/backoff
- empty responses → лог + пропуск окна
- rate limits → `enableRateLimit=True` + ограничитель конкуренции

## 6) Feature Engineering (строго по ТЗ) + indicators

### 6.1 Фичи (точно как в ТЗ)

- Trend&Structure: `ema_50_200_ratio`, `price_ema50_dist`, `ema50_slope`, `ema200_slope`, `hh_hl_flag`, `bos_flag`
- Momentum&Volatility: `rsi_norm`, `atr_norm`, `atr_percentile`, `candle_body_ratio`
- Volume&Liquidity: `vol_ratio`, `vol_delta`, `oi_change`, `funding_rate`
- MarketRegime: `regime_trend`, `regime_vol`, `trend_strength`
- Context: `timeframe_id`, `session_id`, `symbol_group`

### 6.2 Индикаторы

- EMA50/EMA200
- ATR
- VolumeMA
- RSI (фильтр)
- ADX (для trend_strength)
- VWAP (опционально)

Все функции индикаторов — чистые, с type hints, и unit-тестами на простых сериях.

## 7) Market Regime Detection (уровень 1)

- Trend Up/Down через EMA (база: EMA50 vs EMA200 + slope)
- Range через низкий ADX и близость цены к EMA (правило в конфиг)
- High/Low Vol через ATR percentile

Выход: `Regime(trend, vol)` + числовые scores (для фич).

## 8) ML (decision-maker) и инференс

### 8.1 Модели

- Baseline: RandomForestClassifier
- Основная: LightGBM Multiclass

### 8.2 Таргет и confidence (как в ТЗ)

- `decision ∈ {BUY, SELL, HOLD}`
- `confidence = max(P(BUY), P(SELL))`
- если `confidence < threshold` → принудительно HOLD

### 8.3 Пост-ML фильтрация (обязательно)

- `regime == range` → отмена BUY/SELL
- `RR < min_rr` → отмена
- «volatility слишком высокая» → отмена (правило через ATR percentile)

### 8.4 Версионирование

- Модель хранится локально, в БД сохраняем `model_version`, метрики, дату.

## 9) Signal generation, validation, lifecycle

### 9.1 Entry/SL/TP

- Entry zone: область вокруг цены/EMA50 (конфиг — ширина зоны в ATR долях).
- SL/TP через ATR множители (конфиг `k_sl`, `k_tp`), TP1/TP2/TP3 — доли от TP (конфиг).
- RR считается явно.

### 9.2 Причина (Reason)

Собираем короткий машинно-читаемый список фактов:

- Trend: `EMA50 > EMA200`
- Pullback: `price near EMA50`
- Volume: `vol_ratio > 1`
- Regime: `Trend/LowVol`

### 9.3 Жизненный цикл

- NEW: появился BUY/SELL для (symbol, tf)
- UPDATED: изменились уровни (пересчёт ATR) при сохранении направления
- CANCELLED: фильтр/условия нарушены

## 10) Хранение данных (PostgreSQL + SQLAlchemy + Alembic)

### 10.1 Таблицы (минимально необходимые)

- `users`: tg_user_id, created_at, status
- `user_settings`: FK user, exchange, market_type, mode, thresholds, timeframes, frequency_profile
- `user_subscriptions`: FK user, symbol, enabled, tf_mask/override
- `instruments_snapshot`: exchange, market_type, mode, ranked_symbols, computed_at
- `candles`: exchange, market_type, symbol, timeframe, ts, ohlcv
- `derivatives_metrics`: ts, open_interest, funding_rate
- `features`: snapshot per (symbol, tf, ts) (опционально хранить только для train/backtest)
- `signals`: текущий активный сигнал per (symbol, tf)
- `signal_events`: история NEW/UPDATED/CANCELLED
- `model_versions`: версия, метрики, путь к артефакту
- `backtest_runs`: параметры и агрегаты

### 10.2 Политика хранения

- Сырые свечи — храним долго.
- Фичи можно хранить выборочно (для обучения/аналитики) — управляем флагом в конфиге.

## 11) Backtesting + Labeling (строго по ТЗ)

### 11.1 Labeling

- SL/TP: через ATR * k_sl/k_tp
- Горизонт N зависит от TF (маппинг как в ТЗ)
- BUY: TP достигнут раньше SL
- SELL: SL достигнут раньше TP
- HOLD: ни TP, ни SL

### 11.2 Walk-forward

- Разбиение по времени: Train/Val/Test 60/20/20 + walk-forward окна.
- Метрики:
- Winrate, Expectancy, Avg RR, MaxDD
- By TF, By Regime
- Confidence vs outcome

## 12) Scheduler 24/7 (push) + ручной скан

### 12.1 Частота (редкий/умеренный/частый)

В конфиге задаём:

- интервал скана по TF (например, 1m: 60с/120с/300с; 1h: 5м/10м/15м)
- усиление/ослабление threshold (например, «часто» = ниже threshold, но жёстче anti-spam)

### 12.2 Реализация

- Один процесс:
- asyncio loop
- задачи: collectors updater, scanner per timeframe, notifier queue, telegram polling/webhook (на MVP проще polling)

## 13) Логирование и наблюдаемость

- Структурные логи по компонентам: collector/scanner/ml/signal/telegram/db.
- Ошибки не глотаем: лог + безопасный fallback.

## 14) Тестирование (минимум по ТЗ)

- Unit:
- indicators
- feature functions
- labeling
- Не тестируем внешние API.

## 15) Деплой и эксплуатация (РФ, VPS)

- `.env` для секретов: Telegram token, DB url.
- systemd unit + restart policy.
- Миграции Alembic при деплое.

## 16) Документация (всё в docs/)

- `docs/architecture.md`: слои, контракты, схемы.
- `docs/telegram_ux.md`: кнопки/флоу.
- `docs/runbook.md`: запуск локально и на VPS.

## 17) Этапы работ (что делаем по порядку)

1) **Bootstrap проекта**: Poetry + `.venv`, базовая структура папок, конфиг, logging.

2) **Storage слой**: модели SQLAlchemy + Alembic, репозитории.

3) **Telegram delivery**: /start, меню, настройки, подписки (без аналитики).

4) **Сбор данных**: ccxt collectors + сохранение свечей.

5) **Indicators + features**: расчёт индикаторов и фич из ТЗ + тесты.

6) **Regime detector**: реализация + тесты.

7) **Labeling + backtest skeleton**: ATR TP/SL, horizon N, метрики.

8) **ML pipeline**: train/eval, сохранение модели, inference.

9) **Signal pipeline**: generator + validator + lifecycle + dedup.

10) **Scheduler + push**: периодические сканы + fan-out по подпискам.

11) **Полировка UX**: анти-спам, формат сообщений, быстрые действия под алертом.---