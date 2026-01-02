# Техническая спецификация проекта Crypto Signal Bot

## Содержание

1. [Executive Summary](#1-executive-summary)
2. [Общая архитектура системы](#2-общая-архитектура-системы)
3. [Жизненный цикл приложения](#3-жизненный-цикл-приложения)
4. [Компоненты системы](#4-компоненты-системы)
5. [Потоки данных](#5-потоки-данных)
6. [База данных](#6-база-данных)
7. [Telegram интерфейс](#7-telegram-интерфейс)
8. [Интеграции](#8-интеграции)
9. [Обработка ошибок](#9-обработка-ошибок)
10. [Производительность и масштабирование](#10-производительность-и-масштабирование)
11. [Развертывание](#11-развертывание)
12. [Мониторинг и логирование](#12-мониторинг-и-логирование)
13. [Тестирование](#13-тестирование)
14. [Безопасность](#14-безопасность)

---

## 1. Executive Summary

### 1.1 Назначение и целевая аудитория

**Crypto Signal Bot** — это Telegram-бот для автоматического анализа криптовалютных рынков и генерации торговых сигналов на основе машинного обучения. Бот предназначен для трейдеров и инвесторов, которые хотят получать автоматизированные торговые сигналы с объяснением решений.

**Целевая аудитория:**
- Трейдеры, использующие технический анализ
- Инвесторы, ищущие автоматизированные сигналы
- Пользователи, работающие с биржами Binance, Bybit, OKX
- Пользователи, торгующие на Spot и Futures рынках

### 1.2 Основные возможности и функции

**Анализ рынков:**
- Поддержка трёх бирж: Binance, Bybit, OKX
- Анализ Spot и Futures рынков (USDT-M, COIN-M)
- Работа с таймфреймами: 1m, 5m, 15m, 1h, 4h, 1d
- Автоматический отбор инструментов по ликвидности или волатильности

**Генерация сигналов:**
- ML-модель (LightGBM) как основной decision-maker
- Мультиклассовая классификация: BUY, SELL, HOLD
- Адаптивные пороги confidence для разных контекстов
- Автоматический расчёт Entry, Stop Loss, Take Profit уровней
- Расчёт Risk/Reward ratio

**Управление сигналами:**
- Валидация сигналов по правилам (regime, volatility, confidence, R:R)
- Отслеживание исходов сигналов (TP/SL/expired)
- Дедупликация сигналов
- Lifecycle management (NEW/UPDATED/CANCELLED)

**Пользовательский интерфейс:**
- Telegram-бот с интерактивными командами
- Ручное сканирование по запросу
- Настройка индивидуальных параметров (биржа, рынок, таймфреймы, фильтры)
- Подписки на инструменты (watchlist)
- Просмотр статистики и истории сигналов
- Прогресс-трекинг при сканировании

**Автоматизация:**
- Периодическое сканирование рынков по настройкам пользователей
- Автоматическая калибровка порогов на основе win rate
- Отслеживание исходов сигналов каждые 15 минут
- Push-уведомления о новых сигналах

### 1.3 Технологический стек

**Язык программирования:**
- Python 3.11+

**Основные библиотеки:**
- `ccxt` (>=4.0.0) — интеграция с биржами
- `pandas` (>=2.1.0), `numpy` (>=1.26.0) — обработка данных
- `lightgbm` (>=4.0.0) — ML модель
- `scikit-learn` (>=1.3.0) — ML утилиты
- `sqlalchemy` (>=2.0.0), `asyncpg` (>=0.29.0) — работа с БД
- `python-telegram-bot` (>=20.7) — Telegram Bot API
- `loguru` (>=0.7.0) — логирование
- `prometheus-client` (>=0.18.0) — метрики

**База данных:**
- PostgreSQL 14+

**Архитектурный подход:**
- Модульный монолит с чётким разделением ответственности

### 1.4 Ключевые принципы проектирования

**Модульность и разделение ответственности:**
- Каждый модуль решает одну задачу
- Чёткие границы между слоями (Delivery, App, Domain, Infrastructure)
- Отсутствие циклических зависимостей

**Чистые функции:**
- Функции без side effects где возможно
- Явные входы и выходы
- Предсказуемое поведение

**Явные контракты:**
- Использование dataclasses для передачи данных
- Type hints везде
- Валидация через Pydantic

**Конфигурация:**
- Все параметры через Settings (загрузка из .env)
- Никаких магических чисел
- Константы в отдельных модулях

**Production mindset:**
- Обработка ошибок на всех уровнях
- Логирование с контекстом
- Graceful shutdown
- Retry логика для внешних зависимостей

---

## 2. Общая архитектура системы

### 2.1 Архитектурные слои

Система построена по принципу **модульного монолита** с четырьмя основными слоями:

```mermaid
graph TB
    subgraph "Delivery Layer"
        TG[Telegram Bot UI]
        Handlers[Command Handlers]
        Formatters[Message Formatters]
    end
    
    subgraph "App Layer"
        Scheduler[AsyncScheduler]
        Scanner[MarketScanner]
        Notifier[UserNotifier]
        ManualScan[Manual Scan Service]
    end
    
    subgraph "Domain Layer"
        Signals[Signal Generator/Validator]
        Strategy[ML Strategy]
        Analysis[Technical Analysis]
        Backtest[Backtesting]
    end
    
    subgraph "Infrastructure Layer"
        Collectors[Data Collectors]
        Storage[Database]
        Config[Configuration]
    end
    
    TG --> Handlers
    Handlers --> Scanner
    Handlers --> Notifier
    Scanner --> Collectors
    Scanner --> Strategy
    Strategy --> Analysis
    Signals --> Storage
    Notifier --> TG
    Scheduler --> Signals
    ManualScan --> Scanner
```

**Delivery Layer (Telegram UI):**
- Обработка команд пользователей
- Форматирование и отправка сообщений
- Интерактивные клавиатуры
- Прогресс-трекинг

**App Layer (Оркестрация):**
- Планировщик задач (AsyncScheduler)
- Сканер рынка (MarketScanner)
- Уведомления (UserNotifier, SignalBroadcaster)
- Ручное сканирование (ManualScanService)

**Domain Layer (Бизнес-логика):**
- Генерация и валидация сигналов
- ML стратегия и инференс
- Технический анализ (индикаторы, regime detection)
- Бэктестинг

**Infrastructure Layer (Инфраструктура):**
- Сбор данных с бирж (Collectors)
- Хранение данных (PostgreSQL, Repositories)
- Конфигурация и логирование

### 2.2 Принципы проектирования

**Модульность:**
- Каждый модуль решает одну задачу
- Модули не знают о деталях реализации других модулей
- Чистые интерфейсы между модулями

**Разделение ответственности:**
- Delivery Layer не содержит бизнес-логики
- App Layer оркестрирует, но не реализует логику
- Domain Layer не знает о Telegram или БД
- Infrastructure Layer предоставляет абстракции

**Явные контракты:**
- Все данные передаются через dataclasses
- Type hints обязательны
- Валидация входных данных

**Конфигурация:**
- Все параметры через Settings
- Константы в отдельных модулях
- Никаких хардкодов

**Обработка ошибок:**
- Retry для внешних зависимостей
- Graceful degradation
- Логирование с контекстом

### 2.3 Диаграмма архитектуры

```mermaid
graph LR
    subgraph "User"
        U[Telegram User]
    end
    
    subgraph "Delivery Layer"
        Bot[Telegram Bot]
        H[Handlers]
        F[Formatters]
    end
    
    subgraph "App Layer"
        Sch[Scheduler]
        Sc[Scanner]
        N[Notifier]
    end
    
    subgraph "Domain Layer"
        SG[Signal Generator]
        SV[Signal Validator]
        ML[ML Model]
        A[Analysis]
    end
    
    subgraph "Infrastructure"
        C[Collectors]
        DB[(PostgreSQL)]
        Conf[Config]
    end
    
    U --> Bot
    Bot --> H
    H --> Sc
    H --> N
    Sc --> C
    Sc --> ML
    ML --> SG
    SG --> SV
    SV --> DB
    SV --> N
    N --> Bot
    Sch --> Sc
    A --> ML
    C --> DB
```

---

## 3. Жизненный цикл приложения

### 3.1 Запуск приложения

Процесс запуска приложения описан в [`src/app/main.py`](src/app/main.py):

**Инициализация компонентов:**

1. **Загрузка конфигурации:**
   - Загрузка Settings из `.env` файла
   - Настройка логирования (loguru)

2. **Загрузка ML модели:**
   - Поиск обученных моделей в `models/` директории
   - Загрузка последней модели (по дате модификации)
   - Если модель не найдена — бот работает без генерации сигналов

3. **Создание Telegram бота:**
   - Инициализация `Application` из `python-telegram-bot`
   - Регистрация command handlers и callback handlers
   - Регистрация error handler

4. **Создание компонентов App Layer:**
   - `UserNotifier` — для отправки уведомлений
   - `SignalBroadcaster` — для широковещательной рассылки
   - `MarketScanner` — для сканирования рынка
   - `AsyncScheduler` — для планирования задач

5. **Запуск планировщика задач:**
   - Outcome tracking (каждые 15 минут)
   - Threshold calibration (каждые 2 часа)

6. **Запуск Telegram polling:**
   - `updater.start_polling()` с `drop_pending_updates=True`

**Код запуска:**

```python
async def start(self) -> None:
    """Запустить приложение."""
    logger.info("Starting Crypto Signal Bot...")
    
    # Загрузка модели
    model_path = Path(self.settings.model_path)
    model_files = list(model_path.glob("*.joblib")) if model_path.exists() else []
    
    if model_files:
        latest_model = max(model_files, key=lambda p: p.stat().st_mtime)
        self.model = load_model(latest_model)
        logger.info(f"Loaded model: {latest_model}")
    else:
        logger.warning("No trained model found. Signals will not be generated.")
        self.model = None
    
    # Создание Telegram бота
    self.bot_app = create_bot()
    await self.bot_app.initialize()
    await self.bot_app.start()
    
    # Создание компонентов
    if self.model:
        self.notifier = UserNotifier(self.bot_app.bot)
        await self.notifier.start()
        self.broadcaster = SignalBroadcaster(self.notifier)
        self.scanner = MarketScanner(self.model)
        self.scheduler = AsyncScheduler()
        await self.scheduler.start()
        
        # Планирование задач
        self.scheduler.schedule_interval(
            name="outcome_tracking",
            coro_func=check_signal_outcomes_task,
            interval_seconds=15 * 60,
            run_immediately=False,
        )
        
        self.scheduler.schedule_interval(
            name="threshold_calibration",
            coro_func=calibrate_thresholds_task,
            interval_seconds=2 * 60 * 60,
            run_immediately=False,
        )
    
    # Запуск polling
    await self.bot_app.updater.start_polling(drop_pending_updates=True)
    logger.info("Bot started successfully. Press Ctrl+C to stop.")
```

### 3.2 Основной цикл работы

После запуска бот работает в следующих режимах:

**Обработка Telegram команд:**
- Пользователь отправляет команду (`/start`, `/menu`, `/scan`, `/settings`, `/help`)
- Handler обрабатывает команду и выполняет действие
- Результат отправляется пользователю через Telegram

**Периодические задачи (Scheduler):**
- **Outcome tracking** (каждые 15 минут):
  - Проверка pending signals
  - Обновление исходов (TP/SL/expired)
  - Обновление данных для калибровки
  
- **Threshold calibration** (каждые 2 часа):
  - Анализ win rate по контекстам
  - Обновление адаптивных порогов
  - Сохранение конфигурации

**Сканирование рынка:**
- **По запросу пользователя:**
  - Пользователь отправляет `/scan` или нажимает кнопку
  - Запускается `ManualScanService`
  - Прогресс отображается в реальном времени
  - Результаты отправляются пользователю

- **По расписанию (планируется):**
  - На основе настроек пользователей
  - Автоматическое сканирование выбранных таймфреймов
  - Генерация и отправка сигналов

**Генерация и отправка сигналов:**
- Сканирование рынка → сбор данных → feature engineering → ML inference
- Генерация SignalCandidate с Entry/SL/TP
- Валидация сигнала (regime, volatility, confidence, R:R)
- Сохранение в БД
- Широковещательная рассылка подписанным пользователям

### 3.3 Остановка приложения

**Graceful shutdown:**

При получении сигнала `SIGINT` или `SIGTERM`:

1. **Остановка планировщика:**
   - Отмена всех запланированных задач
   - Ожидание завершения текущих задач

2. **Остановка уведомлений:**
   - Завершение обработки очереди уведомлений
   - Закрытие соединений

3. **Остановка Telegram бота:**
   - `updater.stop()` — остановка polling
   - `application.stop()` — остановка приложения
   - `application.shutdown()` — завершение работы

4. **Закрытие соединений:**
   - Закрытие соединений с БД
   - Освобождение ресурсов

**Код остановки:**

```python
async def stop(self) -> None:
    """Остановить приложение."""
    logger.info("Stopping bot...")
    
    if self.scheduler:
        await self.scheduler.stop()
    
    if self.notifier:
        await self.notifier.stop()
    
    if self.bot_app:
        await self.bot_app.updater.stop()
        await self.bot_app.stop()
        await self.bot_app.shutdown()
    
    logger.info("Bot stopped")
```

**Обработка сигналов:**

```python
def signal_handler(sig, frame):
    logger.info(f"Received signal {sig}, shutting down...")
    stop_event.set()

signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)
```

---

## 4. Компоненты системы

### 4.1 Application Layer (`src/app/`)

Application Layer отвечает за оркестрацию работы системы: планирование задач, сканирование рынка, уведомления пользователей.

#### 4.1.1 Application (`main.py`)

**Назначение:** Точка входа приложения, управление жизненным циклом.

**Основные компоненты:**
- `Application` класс — основной класс приложения
- `start()` — запуск всех компонентов
- `stop()` — graceful shutdown

**Инициализация компонентов:**

```12:32:src/app/main.py
class Application:
    """Основное приложение."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.bot_app = None
        self.notifier: UserNotifier | None = None
        self.broadcaster: SignalBroadcaster | None = None
        self.scheduler: AsyncScheduler | None = None
        self.scanner: MarketScanner | None = None
        self.model: MLModel | None = None
```

**Процесс запуска:**
1. Загрузка ML модели из `models/` директории
2. Создание Telegram бота через `create_bot()`
3. Инициализация компонентов (Notifier, Scanner, Scheduler)
4. Планирование периодических задач
5. Запуск Telegram polling

#### 4.1.2 Scheduler (`scheduler.py`)

**Назначение:** Асинхронный планировщик задач для периодического выполнения операций.

**Основные классы:**
- `AsyncScheduler` — планировщик с интервалами
- `ScanScheduler` — планирование сканирований по настройкам пользователей
- `AutoRetrainScheduler` — автоматическое переобучение модели

**AsyncScheduler:**

```21:84:src/app/scheduler.py
class AsyncScheduler:
    """Асинхронный планировщик задач."""

    def __init__(self) -> None:
        self._tasks: dict[str, asyncio.Task] = {}
        self._running = False

    async def start(self) -> None:
        """Запустить планировщик."""
        self._running = True
        logger.info("Scheduler started")

    async def stop(self) -> None:
        """Остановить планировщик."""
        self._running = False

        for name, task in self._tasks.items():
            if not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

        self._tasks.clear()
        logger.info("Scheduler stopped")

    def schedule_interval(
        self,
        name: str,
        coro_func: Callable[[], Coroutine[Any, Any, None]],
        interval_seconds: int,
        run_immediately: bool = True,
    ) -> None:
        """
        Запланировать задачу с интервалом.

        Args:
            name: имя задачи
            coro_func: async функция для выполнения
            interval_seconds: интервал в секундах
            run_immediately: запустить сразу или через интервал
        """
        if name in self._tasks:
            logger.warning(f"Task {name} already scheduled, skipping")
            return

        async def _runner():
            if not run_immediately:
                await asyncio.sleep(interval_seconds)

            while self._running:
                try:
                    await coro_func()
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    logger.error(f"Error in task {name}: {e}")

                await asyncio.sleep(interval_seconds)

        task = asyncio.create_task(_runner())
        self._tasks[name] = task
        logger.info(f"Scheduled task {name} every {interval_seconds}s")
```

**Периодические задачи:**
- **Outcome tracking** (каждые 15 минут): проверка исходов pending signals
- **Threshold calibration** (каждые 2 часа): адаптация порогов на основе win rate

#### 4.1.3 Scanner (`scanner.py`)

**Назначение:** Сканирование рынка для генерации сигналов.

**Основной класс:** `MarketScanner`

**Методы:**
- `scan_timeframe()` — сканирование одного таймфрейма
- `full_scan()` — полный скан рынка по настройкам

**Процесс сканирования:**

```39:123:src/app/scanner.py
    async def scan_timeframe(
        self,
        exchange: Exchange,
        market_type: MarketType,
        timeframe: str,
        symbols: list[str],
        validator: SignalValidator,
    ) -> list[tuple[SignalEventType, SignalCandidate]]:
        """
        Сканировать один таймфрейм.

        Args:
            exchange: биржа
            market_type: тип рынка
            timeframe: таймфрейм
            symbols: список символов
            validator: валидатор

        Returns:
            список (event_type, signal) для уведомления
        """
        collector = get_collector(exchange)
        generator = SignalGenerator(self.model)
        results = []

        for symbol in symbols:
            try:
                # Получаем данные
                candles = await collector.fetch_ohlcv(
                    symbol=symbol,
                    timeframe=timeframe,
                    market_type=market_type,
                    limit=IndicatorConfig.EMA_SLOW + 50,  # Достаточно для всех индикаторов
                )

                if len(candles) < IndicatorConfig.EMA_SLOW + 10:
                    continue

                # Преобразуем в DataFrame
                df = pd.DataFrame([
                    {
                        "timestamp": c.timestamp,
                        "open": float(c.open),
                        "high": float(c.high),
                        "low": float(c.low),
                        "close": float(c.close),
                        "volume": float(c.volume),
                    }
                    for c in candles
                ])

                # Строим фичи
                features = self.feature_builder.build_snapshot(df, symbol, timeframe)
                if features is None:
                    continue

                # Генерируем сигнал
                candidate = generator.generate(
                    df=df,
                    features=features,
                    symbol=symbol,
                    exchange=exchange,
                    market_type=market_type,
                    timeframe=timeframe,
                )

                if candidate is None:
                    continue

                # Обрабатываем через lifecycle manager
                event_type, signal, reason = self.lifecycle_manager.process_candidate(
                    candidate, validator
                )

                if event_type and signal:
                    results.append((event_type, signal))

            except Exception as e:
                logger.error(f"Error scanning {symbol} {timeframe}: {e}")
                continue

            # Rate limiting между символами
            await asyncio.sleep(0.1)

        return results
```

**Особенности:**
- Параллельная обработка символов (с rate limiting)
- Обработка ошибок для каждого символа
- Интеграция с collectors, feature builder, signal generator

#### 4.1.4 Notifier (`notifier.py`)

**Назначение:** Отправка уведомлений пользователям через Telegram.

**Основные классы:**
- `UserNotifier` — сервис отправки уведомлений
- `SignalBroadcaster` — широковещательная рассылка сигналов
- `RateLimiter` — ограничение частоты уведомлений
- `NotificationQueue` — очередь уведомлений с backoff

**UserNotifier:**

```82:139:src/app/notifier.py
class UserNotifier:
    """Сервис отправки уведомлений пользователям."""

    def __init__(self, bot: Bot) -> None:
        self.bot = bot
        self.settings = get_settings()
        self.rate_limiter = RateLimiter(self.settings.max_notifications_per_minute)
        self._queue = NotificationQueue()
        self._running = False
        self._worker_task: asyncio.Task | None = None

    async def start(self) -> None:
        """Запустить обработчик очереди."""
        self._running = True
        self._worker_task = asyncio.create_task(self._process_queue())
        logger.info("Notifier started")

    async def stop(self) -> None:
        """Остановить обработчик."""
        self._running = False
        if self._worker_task:
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass
        logger.info("Notifier stopped")

    async def _process_queue(self) -> None:
        """Обработка очереди уведомлений."""
        while self._running:
            item = await self._queue.get()
            if item is None:
                continue

            user_id = item["user_id"]
            message = item["message"]
            keyboard = item.get("keyboard")

            if not self.rate_limiter.can_send(user_id):
                logger.warning(f"Rate limit exceeded for user {user_id}")
                continue

            try:
                await self.bot.send_message(
                    chat_id=user_id,
                    text=message,
                    parse_mode=ParseMode.MARKDOWN,
                    reply_markup=keyboard,
                )
                self.rate_limiter.record_send(user_id)
                logger.debug(f"Notification sent to {user_id}")

            except TelegramError as e:
                logger.error(f"Failed to send notification to {user_id}: {e}")
                # Retry logic с backoff
                await asyncio.sleep(1)
```

**RateLimiter:**

```30:52:src/app/notifier.py
class RateLimiter:
    """Rate limiter для уведомлений."""

    def __init__(self, max_per_minute: int) -> None:
        self.max_per_minute = max_per_minute
        self._user_timestamps: dict[int, list[datetime]] = defaultdict(list)

    def can_send(self, user_id: int) -> bool:
        """Проверить, можно ли отправить уведомление."""
        now = datetime.now(UTC).replace(tzinfo=None)
        cutoff = now - timedelta(minutes=1)

        # Очищаем старые записи
        self._user_timestamps[user_id] = [
            ts for ts in self._user_timestamps[user_id] if ts > cutoff
        ]

        return len(self._user_timestamps[user_id]) < self.max_per_minute

    def record_send(self, user_id: int) -> None:
        """Записать отправку."""
        self._user_timestamps[user_id].append(datetime.now(UTC).replace(tzinfo=None))
```

**SignalBroadcaster:**

```204:237:src/app/notifier.py
class SignalBroadcaster:
    """Рассылка сигналов подписчикам."""

    def __init__(
        self,
        notifier: UserNotifier,
    ) -> None:
        self.notifier = notifier

    async def broadcast_new_signal(
        self,
        signal: SignalCandidate,
        user_ids: list[int],
    ) -> int:
        """
        Разослать новый сигнал подписчикам.

        Args:
            signal: сигнал
            user_ids: список ID пользователей

        Returns:
            количество отправленных уведомлений
        """
        sent = 0
        for user_id in user_ids:
            await self.notifier.notify_new_signal(user_id, signal)
            sent += 1

        logger.info(
            f"Broadcasted NEW signal {signal.symbol} {signal.timeframe} "
            f"{signal.direction.value} to {sent} users"
        )
        return sent
```

#### 4.1.5 Manual Scan Service (`services/manual_scan.py`)

**Назначение:** Ручное сканирование рынка по запросу пользователя с прогресс-трекингом.

**Основной класс:** `ManualScanService`

**Особенности:**
- Параллельная обработка инструментов (семафор для ограничения)
- Прогресс-трекинг через callback
- Детальная статистика по результатам
- Обработка ошибок для каждого символа

**Метод сканирования:**

```270:416:src/app/services/manual_scan.py
    async def scan_market(
        self,
        exchange: Exchange,
        market_type: MarketType,
        mode: SelectionMode,
        timeframes: list[str],
        top_n: int,
        confidence_threshold: float,
        min_rr: float,
        regime_filter_enabled: bool,
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> ScanSummary:
        """
        Выполнить скан рынка (параллельно).

        Args:
            exchange: биржа
            market_type: тип рынка
            mode: режим отбора инструментов
            timeframes: список таймфреймов
            top_n: количество инструментов
            confidence_threshold: порог уверенности
            min_rr: минимальный Risk/Reward
            regime_filter_enabled: включить фильтр режима
            progress_callback: callback для обновления прогресса (current, total)

        Returns:
            ScanSummary с полной статистикой
        """
        summary = ScanSummary()

        logger.info(f"Scan started: exchange={exchange.value}, market={market_type.value}, mode={mode.value}, top_n={top_n}, timeframes={timeframes}")

        if self.model is None:
            logger.warning("No model loaded, returning empty results")
            return summary

        collector = get_collector(exchange)
        feature_builder = FeatureBuilder()
        generator = SignalGenerator(self.model)
        validator = SignalValidator(
            confidence_threshold=confidence_threshold,
            min_rr=min_rr,
            regime_filter_enabled=regime_filter_enabled,
        )

        # Получаем инструменты
        logger.debug("Fetching ranked instruments...")
        instruments = await get_ranked_instruments(exchange, market_type, mode, top_n)
        logger.info(f"Got {len(instruments)} instruments, creating {len(instruments) * len(timeframes)} tasks")
        symbols = [i.symbol for i in instruments]
        summary.symbols_count = len(symbols)

        # Инициализируем stats_by_tf
        for tf in timeframes:
            summary.stats_by_tf[tf] = TFStats(timeframe=tf)

        # Создаём семафор для ограничения параллелизма
        semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)

        # Создаём задачи для всех символов и таймфреймов
        tasks = []
        for tf in timeframes:
            for symbol in symbols:
                task = self._scan_single_symbol(
                    symbol=symbol,
                    timeframe=tf,
                    exchange=exchange,
                    market_type=market_type,
                    collector=collector,
                    feature_builder=feature_builder,
                    generator=generator,
                    validator=validator,
                    semaphore=semaphore,
                )
                tasks.append((tf, task))

        summary.tasks_total = len(tasks)

        # Выполняем с отслеживанием прогресса
        completed = 0

        # Создаём список корутин для asyncio.as_completed
        task_coros = [t[1] for t in tasks]

        for coro in asyncio.as_completed(task_coros):
            result = await coro
            completed += 1

            if progress_callback:
                try:
                    progress_callback(completed, summary.tasks_total)
                except Exception:
                    pass  # Игнорируем ошибки callback

            tf = result.timeframe
            tf_stats = summary.stats_by_tf[tf]

            # Обновляем debug_stats по причинам
            if result.reason == ScanResultReason.INSUFFICIENT_DATA:
                summary.debug_stats["insufficient_data"] += 1
                summary.stats_total["hold"] += 1
                tf_stats.hold += 1
            elif result.reason == ScanResultReason.NO_FEATURES:
                summary.debug_stats["no_features"] += 1
                summary.stats_total["hold"] += 1
                tf_stats.hold += 1
            elif result.reason == ScanResultReason.NO_CANDIDATE:
                summary.debug_stats["no_candidate"] += 1
                summary.stats_total["hold"] += 1
                tf_stats.hold += 1
            elif result.reason == ScanResultReason.VALIDATION_FAILED:
                summary.debug_stats["validation_failed"] += 1
                summary.stats_total["hold"] += 1
                tf_stats.hold += 1
            elif result.reason == ScanResultReason.ERROR:
                summary.debug_stats["errors"] += 1
                summary.stats_total["hold"] += 1
                tf_stats.hold += 1
            elif result.reason == ScanResultReason.SUCCESS and result.signal is not None:
                summary.signals.append(result.signal)

                if result.signal.direction == SignalDirection.BUY:
                    summary.stats_total["buy"] += 1
                    tf_stats.buy += 1
                elif result.signal.direction == SignalDirection.SELL:
                    summary.stats_total["sell"] += 1
                    tf_stats.sell += 1

                # Обновляем top_signal для TF (по confidence)
                if tf_stats.top_signal is None or result.signal.confidence > tf_stats.top_signal.confidence:
                    tf_stats.top_signal = result.signal

        # Логируем статистику для отладки
        logger.info(
            f"Scan completed: {len(summary.signals)} signals found. "
            f"Debug: insufficient_data={summary.debug_stats['insufficient_data']}, "
            f"no_features={summary.debug_stats['no_features']}, "
            f"no_candidate={summary.debug_stats['no_candidate']}, "
            f"validation_failed={summary.debug_stats['validation_failed']}, "
            f"errors={summary.debug_stats['errors']}"
        )

        # Сортируем сигналы по confidence
        summary.signals.sort(key=lambda s: s.confidence, reverse=True)

        return summary
```

**Результаты сканирования:**
- `ScanSummary` — полная статистика по скану
- `TFStats` — статистика по таймфреймам
- `ScanResult` — результат сканирования одного символа

### 4.2 Data Layer (`src/data/`)

Data Layer отвечает за сбор, обработку и нормализацию данных с бирж.

#### 4.2.1 Collectors (`collectors/`)

**Назначение:** Сбор данных с бирж через ccxt библиотеку.

**Архитектура:**
- `BaseCollector` — абстрактный базовый класс
- `BinanceCollector`, `BybitCollector`, `OKXCollector` — реализации для бирж
- `Factory` pattern для создания коллекторов

**BaseCollector:**

```61:266:src/data/collectors/base.py
class BaseCollector(ABC):
    """Базовый класс коллектора данных с биржи."""

    exchange_id: str = ""
    exchange: Exchange = Exchange.BINANCE

    def __init__(self) -> None:
        self._client: ccxt.Exchange | None = None
        self._settings = get_settings()

    @abstractmethod
    def _create_client(self, market_type: MarketType) -> ccxt.Exchange:
        """Создать клиента биржи для указанного типа рынка."""
        pass

    async def _get_client(self, market_type: MarketType) -> ccxt.Exchange:
        """Получить или создать клиента."""
        # Для простоты создаём каждый раз новый, т.к. опции зависят от market_type
        # В production можно кешировать по market_type
        return self._create_client(market_type)

    async def close(self) -> None:
        """Закрыть соединение."""
        if self._client:
            await self._client.close()
            self._client = None

    async def fetch_ohlcv(
        self,
        symbol: str,
        timeframe: str,
        market_type: MarketType,
        since: datetime | None = None,
        limit: int = 500,
    ) -> list[CandleData]:
        """
        Получить OHLCV данные.

        Args:
            symbol: торговая пара (BTC/USDT)
            timeframe: таймфрейм (1m, 5m, 15m, 1h, 4h, 1d)
            market_type: тип рынка
            since: начальная дата
            limit: максимум свечей

        Returns:
            список CandleData
        """
        client = await self._get_client(market_type)

        try:
            # ... (код обработки Binance Spot патчей) ...

            ccxt_tf = CCXT_TIMEFRAME_MAP.get(timeframe, timeframe)
            since_ms = int(since.timestamp() * 1000) if since else None

            # Таймаут для запроса: 30 секунд
            data = await asyncio.wait_for(
                client.fetch_ohlcv(
                    symbol=symbol,
                    timeframe=ccxt_tf,
                    since=since_ms,
                    limit=limit,
                ),
                timeout=30.0,
            )

            candles = []
            for row in data:
                ts, o, h, low, c, v = row
                candles.append(
                    CandleData(
                        timestamp=datetime.fromtimestamp(ts / 1000, tz=UTC).replace(tzinfo=None),
                        open=Decimal(str(o)),
                        high=Decimal(str(h)),
                        low=Decimal(str(low)),
                        close=Decimal(str(c)),
                        volume=Decimal(str(v)),
                    )
                )

            return candles

        except TimeoutError:
            logger.error(f"Timeout fetching OHLCV {symbol}: request took more than 30 seconds")
            raise
        except ccxt.NetworkError as e:
            logger.error(f"Network error fetching OHLCV {symbol}: {e}")
            raise
        except ccxt.ExchangeError as e:
            logger.error(f"Exchange error fetching OHLCV {symbol}: {e}")
            raise
        finally:
            await client.close()
```

**Поддерживаемые методы:**
- `fetch_ohlcv()` — получение OHLCV данных
- `fetch_ohlcv_history()` — получение истории пачками
- `fetch_ticker()` — получение тикера
- `fetch_tickers()` — получение тикеров для списка символов
- `fetch_markets()` — получение списка рынков
- `fetch_derivatives_data()` — получение данных деривативов (OI, funding)

**Особенности:**
- Поддержка Spot, Futures (USDT-M, COIN-M)
- Rate limiting и retry логика
- Таймауты для запросов (30 секунд)
- Обработка ошибок сети и биржи

#### 4.2.2 Instrument Selector (`instrument_selector.py`)

**Назначение:** Отбор инструментов по ликвидности или волатильности.

**Основной класс:** `InstrumentSelector`

**Режимы отбора:**
- `LIQUIDITY` — по объёму торгов, спреду, open interest
- `VOLATILITY` — по волатильности (ATR percentile, price change)
- `AUTO` — комбинация обоих режимов

**Метод отбора:**

```44:151:src/data/collectors/instrument_selector.py
    async def select_instruments(
        self,
        market_type: MarketType,
        mode: SelectionMode,
        top_n: int | None = None,
    ) -> list[RankedInstrument]:
        """
        Отобрать инструменты по заданному режиму.

        Args:
            market_type: тип рынка
            mode: режим отбора
            top_n: количество инструментов

        Returns:
            отсортированный список инструментов
        """
        if mode == SelectionMode.LIQUIDITY:
            return await self._select_by_liquidity(market_type, top_n)
        elif mode == SelectionMode.VOLATILITY:
            return await self._select_by_volatility(market_type, top_n)
        else:
            # Auto: комбинация
            return await self._select_auto(market_type, top_n)

    async def _select_by_liquidity(
        self,
        market_type: MarketType,
        top_n: int | None = None,
    ) -> list[RankedInstrument]:
        """Отбор по ликвидности."""
        top_n = top_n or LiquidityConfig.TOP_N_DEFAULT

        # Получаем все тикеры
        tickers = await self.collector.fetch_tickers(None, market_type)

        if not tickers:
            logger.warning("No tickers fetched for liquidity selection")
            return []

        # Фильтруем активные USDT пары
        # Поддерживаем оба формата: /USDT (spot) и /USDT:USDT (swap/perpetual для OKX)
        tickers = [
            t for t in tickers 
            if (t.symbol.endswith("/USDT") or t.symbol.endswith("/USDT:USDT") or ":USDT" in t.symbol) 
            and t.volume_24h
        ]

        # Исключаем стейблы и низковолатильные пары
        filtered_tickers = []
        for t in tickers:
            # Извлекаем базовый актив (для OKX swap формат: BTC/USDT:USDT -> BTC)
            symbol_parts = t.symbol.split("/")[0]
            base = symbol_parts.split(":")[0].upper()
            # Пропускаем стейблкоины
            if base in STABLE_COIN_BASES:
                continue
            # Пропускаем пары с малым объёмом
            if t.volume_24h and float(t.volume_24h) < MIN_DAILY_VOLUME_USD:
                continue
            filtered_tickers.append(t)

        tickers = filtered_tickers

        # Нормализуем метрики
        max_volume = max((float(t.volume_24h) for t in tickers if t.volume_24h), default=1)

        ranked = []
        for ticker in tickers:
            volume_score = float(ticker.volume_24h or 0) / max_volume if max_volume > 0 else 0

            # Спред
            spread_pct = None
            if ticker.bid and ticker.ask and ticker.ask > 0:
                spread_pct = float((ticker.ask - ticker.bid) / ticker.ask) * 100
                # Меньше спред = лучше, инвертируем
                spread_score = max(0, 1 - spread_pct / 1)  # Нормализуем, где 1% = 0
            else:
                spread_score = 0.5

            # OI для деривативов (опционально, т.к. не влияет на score)
            oi_score = 0.0
            oi_value = None
            # Пропускаем запрос OI для оптимизации (не влияет на score)
            # Можно включить позже, если понадобится для фильтрации

            # Итоговый score
            score = (
                volume_score * LiquidityConfig.VOLUME_WEIGHT
                + spread_score * LiquidityConfig.SPREAD_WEIGHT
                + oi_score * LiquidityConfig.OI_WEIGHT
            )

            ranked.append(
                RankedInstrument(
                    symbol=ticker.symbol,
                    score=score,
                    volume_24h=ticker.volume_24h,
                    open_interest=oi_value,
                    spread_pct=spread_pct,
                    atr_percentile=None,
                    price_change_pct=None,
                )
            )

        # Сортируем и берём top N
        ranked.sort(key=lambda x: x.score, reverse=True)
        return ranked[:top_n]
```

**Фильтрация:**
- Исключение стейблкоинов
- Минимальный объём торгов (MIN_DAILY_VOLUME_USD)
- Только USDT пары

#### 4.2.3 Preprocessors (`preprocessors/cleaner.py`)

**Назначение:** Проверка качества данных, очистка и нормализация.

**Основные классы:**
- `DataQualityChecker` — проверка качества данных
- `DataQualityReport` — отчёт о качестве
- `MultiExchangeDataNormalizer` — нормализация данных между биржами

**DataQualityChecker:**

```82:150:src/data/preprocessors/cleaner.py
class DataQualityChecker:
    """Проверка качества данных."""

    def __init__(
        self,
        spike_threshold: float = 5.0,       # ATR множитель для детекции спайков
        max_missing_pct: float = 5.0,       # Максимальный % пропусков
        max_zero_volume_pct: float = 10.0,  # Максимальный % нулевых объёмов
        min_candles: int = 200,             # Минимум свечей для анализа
    ) -> None:
        self.spike_threshold = spike_threshold
        self.max_missing_pct = max_missing_pct
        self.max_zero_volume_pct = max_zero_volume_pct
        self.min_candles = min_candles

    def check(
        self,
        df: pd.DataFrame,
        symbol: str,
        timeframe: str,
        exchange: str | None = None,
    ) -> DataQualityReport:
        """
        Проверить качество данных.
        
        Args:
            df: DataFrame с OHLCV
            symbol: торговая пара
            timeframe: таймфрейм
            exchange: биржа
            
        Returns:
            DataQualityReport
        """
        report = DataQualityReport(
            symbol=symbol,
            exchange=exchange,
            timeframe=timeframe,
            total_candles=len(df),
        )

        if len(df) < 10:
            report.is_usable = False
            report.quality_score = 0.0
            report.issues.append("Insufficient data (<10 candles)")
            return report

        # 1. Проверка пропусков
        self._check_gaps(df, timeframe, report)

        # 2. Проверка спайков
        self._check_spikes(df, report)

        # 3. Проверка zero volume
        self._check_zero_volume(df, report)

        # 4. Проверка OHLC consistency
        self._check_ohlc_consistency(df, report)

        # 5. Проверка NaN/Inf
        self._check_nan_inf(df, report)

        # 6. Рассчитываем quality score
        self._calculate_quality_score(report)

        # 7. Определяем usability
        self._determine_usability(report)

        return report
```

**Проверки качества:**
1. **Пропуски свечей** — обнаружение gaps во временном ряду
2. **Аномальные спайки** — детекция резких движений цены
3. **Нулевые объёмы** — проверка на отсутствие торгов
4. **OHLC консистентность** — проверка правильности OHLC данных
5. **NaN/Inf значения** — проверка на некорректные значения

**DataQualityReport:**
- `quality_score` (0-1) — итоговый score качества
- `is_usable` — можно ли использовать данные
- `issues` — список проблем

---

### 4.3 Analysis Layer (`src/analysis/`)

Analysis Layer отвечает за технический анализ данных: расчёт индикаторов, определение рыночного режима.

#### 4.3.1 Indicators (`indicators/core.py`)

**Назначение:** Реализация технических индикаторов для анализа рынка.

**Принципы:**
- Все функции — чистые (без side effects)
- Без inplace операций
- Type hints обязательны

**Доступные индикаторы:**

**EMA (Exponential Moving Average):**

```13:27:src/analysis/indicators/core.py
def calculate_ema(
    series: pd.Series,
    period: int,
) -> pd.Series:
    """
    Рассчитать EMA (Exponential Moving Average).

    Args:
        series: ценовой ряд
        period: период EMA

    Returns:
        Series с EMA
    """
    return series.ewm(span=period, adjust=False).mean()
```

**ATR (Average True Range):**

```30:56:src/analysis/indicators/core.py
def calculate_atr(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    period: int = IndicatorConfig.ATR_PERIOD,
) -> pd.Series:
    """
    Рассчитать ATR (Average True Range).

    Args:
        high: максимумы
        low: минимумы
        close: цены закрытия
        period: период ATR

    Returns:
        Series с ATR
    """
    prev_close = close.shift(1)

    tr1 = high - low
    tr2 = (high - prev_close).abs()
    tr3 = (low - prev_close).abs()

    true_range = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

    return true_range.ewm(span=period, adjust=False).mean()
```

**RSI (Relative Strength Index):**

```59:84:src/analysis/indicators/core.py
def calculate_rsi(
    close: pd.Series,
    period: int = IndicatorConfig.RSI_PERIOD,
) -> pd.Series:
    """
    Рассчитать RSI (Relative Strength Index).

    Args:
        close: цены закрытия
        period: период RSI

    Returns:
        Series с RSI (0-100)
    """
    delta = close.diff()

    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)

    avg_gain = gain.ewm(span=period, adjust=False).mean()
    avg_loss = loss.ewm(span=period, adjust=False).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))

    return rsi.fillna(50)
```

**ADX (Average Directional Index):**

```87:120:src/analysis/indicators/core.py
def calculate_adx(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    period: int = IndicatorConfig.ADX_PERIOD,
) -> pd.Series:
    """
    Рассчитать ADX (Average Directional Index).

    Args:
        high: максимумы
        low: минимумы
        close: цены закрытия
        period: период ADX

    Returns:
        Series с ADX
    """
    plus_dm = high.diff()
    minus_dm = -low.diff()

    plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0.0)
    minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0.0)

    atr = calculate_atr(high, low, close, period)

    plus_di = 100 * (plus_dm.ewm(span=period, adjust=False).mean() / atr)
    minus_di = 100 * (minus_dm.ewm(span=period, adjust=False).mean() / atr)

    dx = 100 * ((plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan))

    adx = dx.ewm(span=period, adjust=False).mean()

    return adx.fillna(0)
```

**Дополнительные функции:**
- `calculate_volume_ma()` — скользящая средняя объёма
- `calculate_vwap()` — Volume Weighted Average Price
- `calculate_percentile()` — расчёт перцентилей
- `calculate_slope()` — наклон линии
- `detect_higher_highs_lows()` — детекция Higher Highs/Lows
- `detect_break_of_structure()` — детекция Break of Structure
- `calculate_candle_body_ratio()` — отношение тела свечи

#### 4.3.2 Regime Detector (`regime_detector/detector.py`)

**Назначение:** Определение рыночного режима (тренд и волатильность).

**Regime dataclass:**

```36:61:src/analysis/regime_detector/detector.py
@dataclass
class Regime:
    """Рыночный режим."""

    trend: RegimeTrend
    volatility: RegimeVolatility

    # Числовые scores для фич
    trend_score: float  # -1 to 1 (down to up)
    volatility_score: float  # 0 to 1 (low to high)
    trend_strength: float  # 0 to 1 (ADX normalized)

    def is_tradeable(self) -> bool:
        """Можно ли торговать в этом режиме."""
        # Не торгуем в range
        return self.trend != RegimeTrend.RANGE

    def to_dict(self) -> dict:
        """Преобразовать в словарь."""
        return {
            "trend": self.trend.value,
            "volatility": self.volatility.value,
            "trend_score": self.trend_score,
            "volatility_score": self.volatility_score,
            "trend_strength": self.trend_strength,
        }
```

**RegimeDetector:**

```64:125:src/analysis/regime_detector/detector.py
class RegimeDetector:
    """Детектор рыночного режима."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.config = IndicatorConfig

    def detect(
        self,
        df: pd.DataFrame,
    ) -> Regime:
        """
        Определить режим рынка.

        Args:
            df: DataFrame с колонками: open, high, low, close, volume

        Returns:
            Regime с определённым режимом

        Raises:
            ValueError: если недостаточно данных
        """
        if len(df) < self.config.EMA_SLOW + 10:
            raise ValueError(f"Insufficient data: need {self.config.EMA_SLOW + 10}, got {len(df)}")

        # Рассчитываем индикаторы
        close = df["close"]
        high = df["high"]
        low = df["low"]

        ema50 = calculate_ema(close, self.config.EMA_FAST)
        ema200 = calculate_ema(close, self.config.EMA_SLOW)
        adx = calculate_adx(high, low, close, self.config.ADX_PERIOD)
        atr = calculate_atr(high, low, close, self.config.ATR_PERIOD)
        atr_percentile = calculate_percentile(atr, window=100)

        # Берём последние значения
        current_price = close.iloc[-1]
        current_ema50 = ema50.iloc[-1]
        current_ema200 = ema200.iloc[-1]
        current_adx = adx.iloc[-1]
        current_atr_pct = atr_percentile.iloc[-1]

        # Определяем тренд
        trend, trend_score = self._detect_trend(
            current_price, current_ema50, current_ema200, current_adx
        )

        # Определяем волатильность
        volatility, volatility_score = self._detect_volatility(current_atr_pct)

        # Trend strength (нормализованный ADX)
        trend_strength = min(current_adx / 100, 1.0) if not pd.isna(current_adx) else 0.0

        return Regime(
            trend=trend,
            volatility=volatility,
            trend_score=trend_score,
            volatility_score=volatility_score,
            trend_strength=trend_strength,
        )
```

**Определение тренда:**
- **UP**: EMA50 > EMA200, цена > EMA200, ADX > threshold
- **DOWN**: EMA50 < EMA200, цена < EMA200, ADX > threshold
- **RANGE**: ADX < threshold (слабый тренд)

**Определение волатильности:**
- **HIGH**: ATR percentile > 75%
- **LOW**: ATR percentile < 25%
- **NORMAL**: между 25% и 75%

### 4.4 Signals Layer (`src/signals/`)

Signals Layer отвечает за генерацию, валидацию и управление жизненным циклом сигналов.

#### 4.4.1 Signal Generator (`generator/signal_generator.py`)

**Назначение:** Генерация SignalCandidate из ML решения с расчётом Entry/SL/TP уровней.

**SignalCandidate:**

```37:99:src/signals/generator/signal_generator.py
@dataclass
class SignalCandidate:
    """Кандидат на сигнал (до валидации)."""

    symbol: str
    exchange: Exchange
    market_type: MarketType
    timeframe: str

    direction: SignalDirection
    confidence: float

    # Новые поля
    adjusted_confidence: float | None
    decision_score: float | None
    risk_level: float | None
    expected_win_rate: float | None

    entry_price: Decimal
    entry_zone_low: Decimal
    entry_zone_high: Decimal

    stop_loss: Decimal
    tp1: Decimal
    tp2: Decimal
    tp3: Decimal

    risk_reward: float

    regime: Regime
    reason: list[str]
    features_snapshot: FeaturesSnapshot | None

    model_version: str
    timestamp: datetime

    def to_dict(self) -> dict[str, Any]:
        """Преобразовать в словарь."""
        return {
            "symbol": self.symbol,
            "exchange": self.exchange.value,
            "market_type": self.market_type.value,
            "timeframe": self.timeframe,
            "direction": self.direction.value,
            "confidence": self.confidence,
            "adjusted_confidence": self.adjusted_confidence,
            "decision_score": self.decision_score,
            "risk_level": self.risk_level,
            "expected_win_rate": self.expected_win_rate,
            "entry_price": str(self.entry_price),
            "entry_zone_low": str(self.entry_zone_low),
            "entry_zone_high": str(self.entry_zone_high),
            "stop_loss": str(self.stop_loss),
            "tp1": str(self.tp1),
            "tp2": str(self.tp2),
            "tp3": str(self.tp3),
            "risk_reward": self.risk_reward,
            "regime_trend": self.regime.trend.value,
            "regime_volatility": self.regime.volatility.value,
            "reason": self.reason,
            "model_version": self.model_version,
            "timestamp": self.timestamp.isoformat(),
        }
```

**SignalGenerator:**

```141:200:src/signals/generator/signal_generator.py
class SignalGenerator:
    """Генератор сигналов с адаптивной логикой."""

    def __init__(
        self,
        model: MLModel,
        use_adaptive: bool = True,
    ) -> None:
        self.model = model
        self.settings = get_settings()
        self.use_adaptive = use_adaptive

    def generate(
        self,
        df: pd.DataFrame,
        features: FeaturesSnapshot,
        symbol: str,
        exchange: Exchange,
        market_type: MarketType,
        timeframe: str,
    ) -> SignalCandidate | None:
        """
        Сгенерировать сигнал.

        Args:
            df: DataFrame с OHLCV данными
            features: снимок фич
            symbol: торговая пара
            exchange: биржа
            market_type: тип рынка
            timeframe: таймфрейм

        Returns:
            SignalCandidate или None если HOLD
        """
        # Определяем режим рынка
        regime = detect_regime(df)

        # Конвертируем regime в числовые значения для ML
        regime_trend = {
            RegimeTrend.UP: 1,
            RegimeTrend.DOWN: -1,
            RegimeTrend.RANGE: 0,
        }.get(regime.trend, 0)

        regime_volatility = {
            RegimeVolatility.HIGH: 1,
            RegimeVolatility.LOW: -1,
            RegimeVolatility.NORMAL: 0,
        }.get(regime.volatility, 0)

        symbol_group = _get_symbol_group(symbol)

        # Получаем предсказание от ML с полным контекстом
        decision = self.model.predict_decision(
            features=features.to_array(),
            symbol=symbol,
            timeframe=timeframe,
            regime_trend=regime_trend,
            regime_volatility=regime_volatility,
            symbol_group=symbol_group,
        )
```

**Процесс генерации:**
1. Определение режима рынка
2. Получение ML предсказания с контекстом
3. Расчёт Entry, Stop Loss, Take Profit уровней через ATR
4. Расчёт Risk/Reward ratio
5. Определение entry zone
6. Формирование reason (объяснение сигнала)

#### 4.4.2 Signal Validator (`validator/signal_validator.py`)

**Назначение:** Валидация сигналов по правилам и управление жизненным циклом.

**SignalValidator:**

```28:100:src/signals/validator/signal_validator.py
class SignalValidator:
    """Валидатор сигналов с пост-ML фильтрами."""

    def __init__(
        self,
        confidence_threshold: float | None = None,
        min_rr: float | None = None,
        regime_filter_enabled: bool = True,
    ) -> None:
        settings = get_settings()

        self.confidence_threshold = confidence_threshold or settings.default_confidence_threshold
        self.min_rr = min_rr or settings.default_min_rr
        self.regime_filter_enabled = regime_filter_enabled

        # Порог высокой волатильности (ATR percentile)
        self.high_vol_threshold = settings.atr_high_vol_percentile

    def validate(self, candidate: SignalCandidate) -> ValidationResult:
        """
        Валидировать кандидат на сигнал.

        Проверки (по ТЗ):
        1. Confidence >= threshold
        2. R:R >= min_rr
        3. Regime != RANGE (если включён фильтр)
        4. Volatility не слишком высокая

        Args:
            candidate: кандидат на сигнал

        Returns:
            ValidationResult
        """
        rejection_reasons = []

        # 1. Проверка confidence
        if candidate.confidence < self.confidence_threshold:
            rejection_reasons.append(
                f"Confidence {candidate.confidence:.0%} < threshold {self.confidence_threshold:.0%}"
            )

        # 2. Проверка R:R
        if candidate.risk_reward < self.min_rr:
            rejection_reasons.append(
                f"R:R {candidate.risk_reward:.1f} < min {self.min_rr:.1f}"
            )

        # 3. Проверка режима (не торгуем в range)
        if self.regime_filter_enabled:
            if candidate.regime.trend == RegimeTrend.RANGE:
                rejection_reasons.append("Regime is RANGE (no trend)")

        # 4. Проверка волатильности
        if candidate.features_snapshot:
            atr_pct = candidate.features_snapshot.atr_percentile * 100
            if atr_pct > self.high_vol_threshold:
                rejection_reasons.append(
                    f"Volatility too high: ATR percentile {atr_pct:.0f}%"
                )

        is_valid = len(rejection_reasons) == 0

        if not is_valid:
            logger.debug(
                f"Signal rejected for {candidate.symbol} {candidate.timeframe}: "
                f"{', '.join(rejection_reasons)}"
            )

        return ValidationResult(
            is_valid=is_valid,
            rejection_reasons=rejection_reasons,
        )
```

**Проверки валидации:**
1. **Confidence threshold** — минимальная уверенность модели
2. **Risk/Reward ratio** — минимальный R:R
3. **Regime filter** — отклонение RANGE режима
4. **Volatility filter** — отклонение высокой волатильности

**SignalLifecycleManager:**

```103:150:src/signals/validator/signal_validator.py
class SignalLifecycleManager:
    """Управление жизненным циклом сигналов."""

    def __init__(self) -> None:
        # Кэш активных сигналов: (symbol, tf) -> last_signal
        self._active_signals: dict[tuple[str, str], SignalCandidate] = {}
        # Время последнего сигнала для дедупликации
        self._last_signal_time: dict[tuple[str, str], datetime] = {}
        # Минимальный интервал между сигналами для одного инструмента/TF
        self._dedup_interval = timedelta(minutes=5)

    def process_candidate(
        self,
        candidate: SignalCandidate,
        validator: SignalValidator,
    ) -> tuple[SignalEventType | None, SignalCandidate | None, str | None]:
        """
        Обработать кандидата на сигнал.

        Returns:
            (event_type, signal, reason):
            - NEW: новый сигнал
            - UPDATED: обновлённый сигнал
            - CANCELLED: отменённый сигнал
            - None: ничего не изменилось
        """
        key = (candidate.symbol, candidate.timeframe)

        # Валидация
        validation = validator.validate(candidate)

        # Проверяем есть ли активный сигнал
        existing = self._active_signals.get(key)

        if not validation.is_valid:
            # Если есть активный сигнал в том же направлении - отменяем
            if existing and existing.direction == candidate.direction:
                del self._active_signals[key]
                return (
                    SignalEventType.CANCELLED,
                    existing,
                    "; ".join(validation.rejection_reasons),
                )
            return None, None, None

        # Проверяем дедуп
        last_time = self._last_signal_time.get(key)
        if last_time and (candidate.timestamp - last_time) < self._dedup_interval:
```

**Lifecycle events:**
- **NEW** — новый сигнал
- **UPDATED** — обновлённый сигнал (изменение параметров)
- **CANCELLED** — отменённый сигнал (не прошёл валидацию)

**Дедупликация:**
- Минимальный интервал между сигналами (5 минут)
- Один активный сигнал на (symbol, timeframe)

#### 4.4.3 Outcome Tracker (`outcome_tracker.py`)

**Назначение:** Отслеживание исходов сигналов (TP/SL/expired) для калибровки.

**OutcomeTracker:**

```31:85:src/signals/outcome_tracker.py
class OutcomeTracker:
    """Трекер исходов сигналов."""

    def __init__(self) -> None:
        self.settings = get_settings()

    @retry_db_operation()
    async def check_pending_signals(self, max_signals: int = 50) -> dict[str, int]:
        """
        Проверить pending сигналы и обновить их outcomes.
        
        Returns:
            Статистика: {"checked": N, "tp": N, "sl": N, "expired": N, "errors": N}
        """
        stats = {"checked": 0, "tp": 0, "sl": 0, "expired": 0, "errors": 0}

        async with get_async_session() as session:
            repo = SignalRepository(session)

            # Получаем сигналы без outcome, созданные достаточно давно
            signals = await repo.get_signals_for_outcome_check(
                min_age_minutes=60,  # минимум 1 час назад
                limit=max_signals
            )

            if not signals:
                logger.debug("No pending signals to check")
                return stats

            logger.info(f"Checking outcomes for {len(signals)} signals")

            for signal in signals:
                try:
                    outcome = await self._check_signal_outcome(signal)
                    if outcome:
                        await repo.update_signal_outcome(
                            signal_id=signal.id,
                            outcome=outcome["outcome"],
                            actual_pnl_pct=outcome["pnl_pct"],
                            exit_price=outcome.get("exit_price"),
                            exit_time=outcome.get("exit_time"),
                        )
                        stats["checked"] += 1
                        stats[outcome["outcome"]] += 1
                except Exception as e:
                    log_signal_error(
                        e,
                        signal_id=signal.id,
                        symbol=signal.symbol,
                        timeframe=signal.timeframe,
                    )
                    stats["errors"] += 1

        logger.info(f"Outcome check complete: {stats}")
        return stats
```

**Процесс проверки:**
1. Получение pending signals (без outcome, созданные >1 часа назад)
2. Для каждого сигнала:
   - Получение данных с биржи за период horizon
   - Проверка достижения TP или SL
   - Определение outcome (tp/sl/expired)
3. Обновление outcome в БД

**Outcomes:**
- **TP** — Take Profit достигнут
- **SL** — Stop Loss достигнут
- **expired** — ни TP, ни SL не достигнуты за horizon

#### 4.4.4 Calibration Service (`calibration_service.py`)

**Назначение:** Автоматическая калибровка адаптивных порогов на основе win rate.

**CalibrationService:**

```34:149:src/signals/calibration_service.py
class CalibrationService:
    """
    Сервис автоматической калибровки порогов на основе реальных результатов.
    
    Логика:
    1. Получает сигналы с outcomes из БД
    2. Группирует по контекстам (symbol_group, regime, timeframe)
    3. Вычисляет win rate для каждого контекста
    4. Обновляет пороги в AdaptiveThreshold:
       - Если win rate высокий (>60%) → снижает порог
       - Если win rate низкий (<50%) → повышает порог
    5. Сохраняет историю калибровок для анализа
    """

    def __init__(self) -> None:
        self.threshold_manager = get_threshold_manager()
        self.decision_logger = get_decision_logger()
        self.settings = get_settings()
        self._history_path = Path(self.settings.calibration_history_path)

    @retry_db_operation()
    async def calibrate_thresholds(
        self,
        lookback_days: int = 7,
        min_samples_per_context: int = 10,
    ) -> dict[str, Any]:
        """
        Откалибровать пороги на основе недавних результатов.
        
        Args:
            lookback_days: сколько дней истории учитывать
            min_samples_per_context: минимум сэмплов для обновления порога
            
        Returns:
            Статистика калибровки
        """
        cutoff_date = (datetime.now(UTC) - timedelta(days=lookback_days)).replace(tzinfo=None)

        # Собираем статистику по контекстам
        context_stats = await self._collect_context_stats(cutoff_date)

        if not context_stats:
            logger.info("No outcomes available for calibration")
            return {"updated": 0, "insufficient_data": 0}

        stats = {
            "updated": 0,
            "insufficient_data": 0,
            "contexts_analyzed": len(context_stats),
            "adjustments": [],
        }

        # Обновляем пороги для каждого контекста
        for context_key, data in context_stats.items():
            if data["sample_size"] < min_samples_per_context:
                stats["insufficient_data"] += 1
                continue

            # Парсим контекст
            parts = context_key.split("_")
            symbol_group = int(parts[0])
            regime_trend = int(parts[1])
            regime_volatility = int(parts[2])
            timeframe = parts[3]

            win_rate = data["win_rate"]
            sample_size = data["sample_size"]

            # Конвертируем int в enum для threshold_manager
            trend_map = {1: RegimeTrend.UP, -1: RegimeTrend.DOWN, 0: RegimeTrend.RANGE}
            vol_map = {1: RegimeVolatility.HIGH, -1: RegimeVolatility.LOW, 0: RegimeVolatility.NORMAL}

            trend = trend_map.get(regime_trend, RegimeTrend.RANGE)
            vol = vol_map.get(regime_volatility, RegimeVolatility.NORMAL)

            # Получаем текущий порог
            old_threshold = self.threshold_manager.get_threshold(
                symbol_group=symbol_group,
                regime_trend=trend,
                regime_volatility=vol,
                timeframe=timeframe,
            )

            # Обновляем базовый порог в AdaptiveThreshold
            self.threshold_manager.update_from_performance(
                symbol_group=symbol_group,
                regime_trend=trend.value,
                regime_volatility=vol.value,
                timeframe=timeframe,
                win_rate=win_rate,
                sample_size=sample_size,
            )

            # Получаем новый порог
            new_threshold = self.threshold_manager.get_threshold(
                symbol_group=symbol_group,
                regime_trend=trend,
                regime_volatility=vol,
                timeframe=timeframe,
            )

            if abs(new_threshold - old_threshold) > 0.001:
                adjustment = {
                    "context": context_key,
                    "old_threshold": round(old_threshold, 3),
                    "new_threshold": round(new_threshold, 3),
                    "win_rate": round(win_rate, 3),
                    "sample_size": sample_size,
                }
                stats["adjustments"].append(adjustment)
                stats["updated"] += 1

                logger.info(
                    f"Calibrated {context_key}: threshold {old_threshold:.3f} → {new_threshold:.3f} "
                    f"(WR={win_rate:.1%}, n={sample_size})"
                )
```

**Процесс калибровки:**
1. Сбор статистики по контекстам (symbol_group, regime, timeframe)
2. Расчёт win rate для каждого контекста
3. Обновление порогов:
   - Win rate > 60% → снижение порога (больше сигналов)
   - Win rate < 50% → повышение порога (меньше, но качественнее)
4. Сохранение истории калибровок

**История калибровок:**
- Сохранение в JSON файл
- Метрики по контекстам
- История изменений порогов

---

### 4.5 Storage Layer (`src/storage/`)

Storage Layer отвечает за работу с базой данных: модели, подключения, репозитории.

#### 4.5.1 Database Models (`models.py`)

**Основные модели:**

**User:**
- `tg_user_id` — Telegram user ID (unique)
- `username`, `first_name`, `last_name`
- `is_active` — активность пользователя
- Relationships: `settings`, `subscriptions`

**UserSettings:**
- `exchange` — биржа (Binance, Bybit, OKX)
- `market_type` — тип рынка (Spot, Futures)
- `selection_mode` — режим отбора (Liquidity, Volatility, Auto)
- `timeframes` — список таймфреймов (JSON)
- `confidence_threshold` — порог уверенности
- `min_rr` — минимальный Risk/Reward
- `regime_filter_enabled` — включить фильтр режима
- `auto_subscribe` — авто-подписка
- `top_n` — количество инструментов

**Signal:**
- `exchange`, `market_type`, `symbol`, `timeframe`
- `direction` — BUY/SELL
- `entry_price`, `stop_loss`, `tp1`, `tp2`, `tp3`
- `risk_reward` — Risk/Reward ratio
- `confidence` — уверенность модели
- `regime_trend`, `regime_volatility`
- `outcome` — TP/SL/expired (после проверки)
- `actual_pnl_pct` — фактический PnL

**Candle:**
- `exchange`, `market_type`, `symbol`, `timeframe`
- `timestamp` — время свечи
- `open`, `high`, `low`, `close`, `volume`
- Unique constraint: (exchange, market_type, symbol, timeframe, timestamp)

**ModelDecision:**
- Логирование решений ML модели для анализа
- `features_snapshot` — снимок фичей (JSON)
- `predicted_direction`, `confidence`, `probabilities`

#### 4.5.2 Database Connection (`database.py`)

**Подключение к PostgreSQL:**

```23:47:src/storage/database.py
def get_async_engine():
    """Получить асинхронный engine."""
    settings = get_settings()
    # Заменяем postgresql:// на postgresql+asyncpg://
    async_url = settings.database_url.replace("postgresql://", "postgresql+asyncpg://")
    return create_async_engine(
        async_url,
        echo=False,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        pool_recycle=settings.db_pool_recycle,
        pool_pre_ping=True,  # Проверка соединения перед использованием
    )


# Sync session factory (для Alembic и скриптов)
SyncSessionLocal = sessionmaker(bind=get_sync_engine(), expire_on_commit=False)

# Async session factory
AsyncSessionLocal = async_sessionmaker(
    bind=get_async_engine(),
    class_=AsyncSession,
    expire_on_commit=False,
)
```

**Async Session Context Manager:**

```50:64:src/storage/database.py
@asynccontextmanager
async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    """Контекстный менеджер для async сессии."""
    from src.config import get_logger
    from src.config.error_logging import log_db_error
    
    logger = get_logger(__name__)
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception as e:
            await session.rollback()
            log_db_error(e, operation="session_commit")
            raise
```

**Особенности:**
- Connection pooling (pool_size, max_overflow)
- Pool pre-ping для проверки соединений
- Автоматический rollback при ошибках
- Retry логика через `@retry_db_operation()` декоратор

#### 4.5.3 Repositories (`repositories/`)

**UserRepository:**
- `get_or_create()` — получить или создать пользователя
- `get_by_tg_id()` — получить по Telegram ID
- `update_settings()` — обновить настройки

**SignalRepository:**
- `create_signal()` — создать сигнал
- `get_signals_for_outcome_check()` — получить pending signals
- `update_signal_outcome()` — обновить outcome
- `get_signals_history()` — история сигналов
- `get_active_signals()` — активные сигналы

**CandleRepository:**
- `save_candles()` — сохранить свечи (bulk insert)
- `get_candles()` — получить свечи по фильтрам

**DecisionRepository:**
- `log_decision()` — логировать решение ML модели
- `get_decisions()` — получить решения для анализа

### 4.6 Delivery Layer (`src/delivery/telegram/`)

Delivery Layer отвечает за Telegram интерфейс: обработку команд, форматирование сообщений, клавиатуры.

#### 4.6.1 Bot Initialization (`bot.py`)

**Создание бота:**

```86:258:src/delivery/telegram/bot.py
def create_bot() -> Application:
    """Создать и настроить Telegram бота."""
    settings = get_settings()

    app = Application.builder().token(settings.telegram_token).build()

    # Команды
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("menu", cmd_menu))
    app.add_handler(CommandHandler("settings", cmd_settings))
    app.add_handler(CommandHandler("scan", cmd_scan))
    app.add_handler(CommandHandler("help", cmd_help))

    # Админ-команды (калибровка и статистика)
    app.add_handler(CommandHandler("calibration", cmd_calibration_report))
    app.add_handler(CommandHandler("calibrate_now", cmd_calibrate_now))

    # Callback handlers - главное меню
    app.add_handler(CallbackQueryHandler(callback_menu, pattern=f"^{CallbackData.MENU}$"))
    app.add_handler(CallbackQueryHandler(callback_scan_now, pattern=f"^{CallbackData.SCAN_NOW}$"))
    # ... (остальные handlers)

    # Error handler
    app.add_error_handler(error_handler)

    logger.info("Telegram bot configured")

    return app
```

**Error Handler:**

```73:83:src/delivery/telegram/bot.py
async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Глобальный обработчик ошибок Telegram бота."""
    if isinstance(context.error, BadRequest):
        error_msg = str(context.error)
        # Игнорируем ошибки устаревших callback queries
        if "query is too old" in error_msg.lower() or "query id is invalid" in error_msg.lower():
            logger.warning(f"Ignored old callback query: {error_msg}")
            return
    
    # Логируем остальные ошибки
    logger.error(f"Telegram bot error: {context.error}", exc_info=context.error)
```

#### 4.6.2 Command Handlers (`handlers.py`)

**Основные команды:**

- `/start` — регистрация пользователя и приветствие
- `/menu` — главное меню
- `/scan` — ручное сканирование рынка
- `/settings` — настройки пользователя
- `/help` — справка

**Callback handlers:**
- Выбор биржи, рынка, режима отбора
- Настройка таймфреймов, фильтров
- Управление подписками
- Просмотр сигналов и статистики

**Пример обработчика:**

```63:96:src/delivery/telegram/handlers.py
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик /start."""
    try:
        logger.info(f"Received /start command from user: {update.effective_user.id if update.effective_user else 'unknown'}")

        if not update.effective_user or not update.message:
            logger.warning("cmd_start: Missing effective_user or message")
            return

        tg_user = update.effective_user
        logger.info(f"Processing /start for user {tg_user.id} (@{tg_user.username})")

        async with get_async_session() as session:
            repo = UserRepository(session)
            user, created = await repo.get_or_create(
                tg_user_id=tg_user.id,
                username=tg_user.username,
                first_name=tg_user.first_name,
                last_name=tg_user.last_name,
            )

            if created:
                logger.info(f"New user registered: {tg_user.id} (@{tg_user.username})")

            settings = user.settings
            text = format_main_menu(settings)

        logger.info(f"Sending response to user {tg_user.id}")
        await update.message.reply_text(
            text,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=get_main_menu_keyboard(),
        )
        logger.info(f"Successfully sent /start response to user {tg_user.id}")
    except Exception as e:
        logger.exception(f"Error in cmd_start: {e}")
        if update.message:
            try:
                await update.message.reply_text(f"❌ Ошибка при обработке команды: {str(e)[:100]}")
            except Exception:
                pass
```

#### 4.6.3 Formatters (`formatters.py`)

**Назначение:** Форматирование сообщений для Telegram.

**Основные функции:**
- `format_signal_new()` — форматирование нового сигнала
- `format_signal_enhanced()` — расширенное форматирование с объяснениями
- `format_scan_results_v2()` — результаты сканирования
- `format_settings_menu()` — меню настроек
- `format_main_menu()` — главное меню

**Особенности:**
- Markdown форматирование
- Эмодзи для визуализации
- Объяснение причин отклонения сигналов
- Детальная информация о сигналах

#### 4.6.4 Keyboards (`keyboards.py`)

**Назначение:** Inline клавиатуры для интерактивного взаимодействия.

**Основные клавиатуры:**
- `get_main_menu_keyboard()` — главное меню
- `get_settings_keyboard()` — настройки
- `get_exchange_keyboard()` — выбор биржи
- `get_timeframes_keyboard()` — выбор таймфреймов
- `get_scan_results_keyboard()` — действия с результатами сканирования

**Callback Data:**
- Структурированные callback data через `CallbackData` enum
- Парсинг через регулярные выражения
- Поддержка пагинации и фильтров

---

### 4.7 Configuration Layer (`src/config/`)

#### 4.7.1 Settings (`settings.py`)

**Назначение:** Загрузка конфигурации из `.env` файла через Pydantic.

**Основные параметры:**
- `telegram_token` — токен Telegram бота
- `database_url` — URL подключения к PostgreSQL
- `model_path` — путь к ML моделям
- `default_confidence_threshold` — порог уверенности по умолчанию
- `default_min_rr` — минимальный Risk/Reward
- `threshold_config_path` — путь к конфигурации адаптивных порогов
- `calibration_history_path` — путь к истории калибровок

#### 4.7.2 Logging (`logging.py`)

**Настройка loguru:**

```15:54:src/config/logging.py
def setup_logging(settings: Settings) -> None:
    """
    Настроить логирование для приложения.

    Args:
        settings: объект настроек с уровнем логирования
    """
    # Удаляем дефолтный handler
    logger.remove()

    # Формат для консоли
    console_format = (
        "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
        "<level>{message}</level>"
    )

    # Добавляем консольный вывод
    logger.add(
        sys.stderr,
        format=console_format,
        level=settings.log_level,
        colorize=True,
        backtrace=True,
        diagnose=True,
    )

    # Файловый лог (ротация по размеру)
    logger.add(
        "logs/bot_{time:YYYY-MM-DD}.log",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} | {message}",
        level="DEBUG",
        rotation="100 MB",
        retention="30 days",
        compression="gz",
        enqueue=True,  # потокобезопасность
    )

    logger.info(f"Logging configured with level: {settings.log_level}")
```

**Особенности:**
- Структурированное логирование
- Ротация логов по размеру (100 MB)
- Хранение 30 дней
- Сжатие старых логов (gz)

### 4.8 Monitoring Layer (`src/monitoring/`)

#### 4.8.1 Metrics (`metrics.py`)

**Назначение:** Prometheus метрики для мониторинга системы.

**Основные метрики:**
- `signals_total` — общее количество сигналов
- `signal_win_rate` — win rate сигналов
- `data_quality_score` — качество данных
- `model_inference_time` — время инференса модели
- `alerts_total` — количество алёртов

**AlertManager:**

```105:150:src/monitoring/metrics.py
class AlertManager:
    """
    Менеджер алёртов.
    
    Отслеживает метрики и генерирует алёрты при превышении порогов.
    """

    def __init__(
        self,
        config: AlertConfig | None = None,
        alert_callback: Callable[[Alert], None] | None = None,
    ) -> None:
        self.config = config or AlertConfig()
        self._alert_callback = alert_callback

        # Tracking state
        self._recent_outcomes: list[tuple[datetime, str]] = []  # (timestamp, "tp"|"sl")
        self._recent_errors: list[datetime] = []
        self._consecutive_errors = 0
        self._last_signal_time: datetime | None = None
        self._signals_today = 0
        self._filtered_today = 0

        # Active alerts (to avoid duplicates)
        self._active_alerts: set[str] = set()

    def set_alert_callback(self, callback: Callable[[Alert], None]) -> None:
        """Установить callback для отправки алёртов."""
        self._alert_callback = callback

    def record_outcome(self, outcome: str) -> None:
        """Записать исход сигнала для мониторинга WR."""
        now = datetime.now(UTC)
        self._recent_outcomes.append((now, outcome))

        # Очищаем старые записи
        cutoff = now - timedelta(hours=self.config.win_rate_window_hours)
        self._recent_outcomes = [(t, o) for t, o in self._recent_outcomes if t > cutoff]

        # Проверяем WR
        self._check_win_rate()

    def record_signal(self) -> None:
        """Записать генерацию сигнала."""
        now = datetime.now(UTC)
        self._last_signal_time = now
```

**Типы алёртов:**
- Низкий win rate (< 45%)
- Проблемы с качеством данных
- Высокий rejection rate (> 95%)
- Последовательные ошибки
- Отсутствие сигналов

---

## 5. Потоки данных

### 5.1 Поток генерации сигнала

```mermaid
graph TD
    A[User Request /scan] --> B[UserSettings из БД]
    B --> C[MarketScanner.scan_timeframe]
    C --> D[InstrumentSelector.get_ranked_instruments]
    D --> E[BaseCollector.fetch_ohlcv]
    E --> F[DataCleaner.clean_with_qa]
    F --> G[FeatureBuilder.build_snapshot]
    G --> H[MLModel.predict_decision]
    H --> I[SignalGenerator.generate]
    I --> J[SignalValidator.validate]
    J --> K{Valid?}
    K -->|Yes| L[SignalRepository.save]
    K -->|No| M[Reject]
    L --> N[SignalBroadcaster.broadcast]
    N --> O[UserNotifier.notify]
    O --> P[Telegram Bot]
```

**Описание:**
1. Пользователь отправляет `/scan` или запускается автоматическое сканирование
2. Загружаются настройки пользователя из БД
3. Отбираются инструменты по режиму (Liquidity/Volatility)
4. Для каждого символа собираются OHLCV данные
5. Данные очищаются и проверяются на качество
6. Строятся фичи для ML модели
7. ML модель делает предсказание
8. Генерируется SignalCandidate с Entry/SL/TP
9. Сигнал валидируется по правилам
10. Валидный сигнал сохраняется в БД
11. Сигнал рассылается подписанным пользователям

### 5.2 Поток уведомлений

```mermaid
graph TD
    A[Signal Generated] --> B[SignalBroadcaster.broadcast]
    B --> C[UserNotifier.get_subscribed_users]
    C --> D[RateLimiter.check]
    D --> E{Can Send?}
    E -->|Yes| F[NotificationQueue.put]
    E -->|No| G[Skip]
    F --> H[Worker Task _process_queue]
    H --> I[Telegram Bot.send_message]
```

**Особенности:**
- Rate limiting (max_notifications_per_minute)
- Очередь уведомлений с backoff
- Асинхронная обработка

### 5.3 Поток outcome tracking

```mermaid
graph TD
    A[Scheduler каждые 15 мин] --> B[OutcomeTracker.check_pending_signals]
    B --> C[SignalRepository.get_signals_for_outcome_check]
    C --> D[BaseCollector.fetch_ohlcv]
    D --> E[OutcomeTracker._check_signal_outcome]
    E --> F{TP/SL hit?}
    F -->|TP| G[Update outcome=TP]
    F -->|SL| H[Update outcome=SL]
    F -->|None| I[Update outcome=expired]
    G --> J[CalibrationService.update_calibration_data]
    H --> J
    I --> J
```

---

## 6. База данных

### 6.1 Схема базы данных

**Основные таблицы:**

- `users` — пользователи Telegram
- `user_settings` — настройки пользователей
- `user_subscriptions` — подписки на инструменты
- `signals` — торговые сигналы
- `signal_events` — события сигналов (NEW/UPDATED/CANCELLED)
- `candles` — OHLCV данные
- `model_decisions` — решения ML модели
- `backtest_runs` — результаты бэктестов
- `threshold_configs` — конфигурация порогов

### 6.2 Индексы

- `ix_users_tg_user_id` — индекс на `users.tg_user_id`
- `ix_candles_lookup` — составной индекс на (exchange, market_type, symbol, timeframe, timestamp)
- `ix_signals_lookup` — индекс на (exchange, market_type, symbol, timeframe, created_at)

### 6.3 Миграции

- Alembic для управления миграциями
- Версионирование схемы БД
- История миграций в `alembic/versions/`

---

## 7. Telegram интерфейс

### 7.1 Команды

- `/start` — регистрация и приветствие
- `/menu` — главное меню
- `/scan` — ручное сканирование рынка
- `/settings` — настройки пользователя
- `/help` — справка

### 7.2 Интерактивные функции

- Выбор биржи (Binance, Bybit, OKX)
- Выбор рынка (Spot, Futures)
- Выбор режима отбора (Liquidity, Volatility, Auto)
- Настройка таймфреймов
- Настройка фильтров (confidence, R:R, regime)
- Подписки на инструменты (watchlist)
- Просмотр последних сигналов
- Статистика

### 7.3 UX особенности

- Прогресс-трекинг при сканировании
- Объяснение причин отклонения сигналов
- Детальная информация о сигналах
- Быстрые действия (lower confidence, lower R:R)

---

## 8. Интеграции

### 8.1 Exchange APIs

**Поддерживаемые биржи:**
- **Binance**: Spot и Futures через ccxt
- **Bybit**: Spot, USDT-M, COIN-M через ccxt
- **OKX**: Spot и Futures через ccxt

**Особенности:**
- Rate limiting и retry логика
- Таймауты для запросов (30 секунд)
- Обработка ошибок API
- Поддержка различных форматов символов

### 8.2 Telegram Bot API

- `python-telegram-bot` библиотека (>=20.7)
- Polling mode
- Error handling для устаревших queries
- Webhook mode (опционально)

---

## 9. Обработка ошибок

### 9.1 Стратегии обработки

- **Retry для DB операций** — через `@retry_db_operation()` декоратор
- **Retry для API запросов** — через ccxt встроенные механизмы
- **Graceful degradation** — продолжение работы при частичных сбоях
- **Error logging с контекстом** — через `log_error_with_context()`

### 9.2 Типы ошибок

- **Network errors** — API недоступен, таймауты
- **Data quality errors** — плохие данные, пропуски
- **Model errors** — модель не загружена
- **Validation errors** — недостаточно данных

---

## 10. Производительность и масштабирование

### 10.1 Оптимизации

- Асинхронная обработка (asyncio)
- Параллельное сканирование символов (семафор для ограничения)
- Connection pooling для БД
- Кэширование модели

### 10.2 Ограничения

- Rate limits бирж
- Telegram rate limits (max_notifications_per_minute)
- Latency inference модели
- Размер БД

---

## 11. Развертывание

### 11.1 Требования

- Python 3.11+
- PostgreSQL 14+
- Зависимости из `pyproject.toml`

### 11.2 Установка

```bash
# Создание виртуального окружения
python -m venv .venv
source .venv/bin/activate  # или .venv\Scripts\activate на Windows

# Установка зависимостей
pip install -e ".[dev]"

# Настройка .env
cp env.example .env
# Отредактировать .env, указать TELEGRAM_TOKEN и DATABASE_URL

# Создание БД и миграции
alembic upgrade head

# Запуск бота
python start_bot.py
```

### 11.3 Docker (опционально)

- Dockerfile для контейнеризации
- docker-compose.yml для оркестрации
- Production конфигурация

---

## 12. Мониторинг и логирование

### 12.1 Логирование

- Структурированные логи (loguru)
- Ротация логов (100 MB, 30 дней)
- Уровни логирования (DEBUG, INFO, WARNING, ERROR)
- Контекст в логах (имя модуля, функция, строка)

### 12.2 Метрики

- Prometheus metrics (опционально)
- Signal metrics (count, win rate, confidence distribution)
- Data quality metrics
- System metrics (latency, errors)

### 12.3 Алерты

- AlertManager для критических событий
- Низкий win rate
- Высокий rejection rate
- Ошибки системы

---

## 13. Тестирование

### 13.1 Unit тесты

- Тесты для feature functions
- Тесты для labeling
- Тесты для индикаторов

### 13.2 Integration тесты

- Тесты полного pipeline
- Тесты с реальными данными (моки API)

---

## 14. Безопасность

### 14.1 Защита данных

- Безопасное хранение токенов (env vars)
- Валидация входных данных
- SQL injection protection (SQLAlchemy ORM)

### 14.2 Rate Limiting

- Ограничение частоты уведомлений
- Ограничение запросов к API
- Защита от спама

---

## Заключение

Данный документ описывает техническую архитектуру и реализацию Crypto Signal Bot — системы для автоматической генерации торговых сигналов на основе машинного обучения. Бот построен как модульный монолит с чётким разделением ответственности между слоями, что обеспечивает масштабируемость и поддерживаемость кода.

**Ключевые особенности:**
- Модульная архитектура с разделением на слои
- Асинхронная обработка для производительности
- Адаптивные пороги на основе реальных результатов
- Comprehensive мониторинг и логирование
- Интуитивный Telegram интерфейс

**Дополнительная документация:**
- [ML Model Technical Specification](ML_MODEL_TECHNICAL_SPEC.md) — подробное описание ML модели
- [Architecture Overview](architecture.md) — обзор архитектуры

