# Crypto Signal Bot

Telegram-бот для анализа криптовалютных рынков и генерации торговых сигналов BUY/SELL/HOLD.

## Возможности

- Анализ рынков Binance, Bybit, OKX (Spot, Futures)
- Определение рыночного режима (Trend/Range, High/Low Volatility)
- ML-модель (LightGBM) как основной decision-maker
- Push-уведомления и ручной скан по запросу
- Публичный бот с индивидуальными настройками пользователей

## Требования

- Python 3.11+
- PostgreSQL 14+

## Установка

```bash
# Клонировать репозиторий
git clone <repo_url>
cd telegrammbot

# Создать виртуальное окружение
python -m venv .venv
source .venv/bin/activate

# Установить зависимости
pip install -e ".[dev]"

# Скопировать и настроить конфиг
cp env.example .env
# Отредактировать .env, указать TELEGRAM_TOKEN и DATABASE_URL

# Создать БД и применить миграции
alembic upgrade head

# Запустить бота
python -m src.app.main
```

## Структура проекта

```
src/
├── config/          # Конфигурация, константы, логирование
├── data/
│   ├── collectors/  # Сбор данных с бирж (ccxt)
│   └── preprocessors/  # Предобработка данных
├── analysis/
│   ├── indicators/  # Индикаторы (EMA, ATR, RSI, ADX)
│   └── regime_detector/  # Определение режима рынка
├── strategy/
│   ├── rule_engine/  # Пост-ML фильтры
│   └── ml_engine/    # ML модель и инференс
├── signals/
│   ├── generator/   # Генерация сигналов
│   └── validator/   # Валидация и lifecycle
├── storage/         # SQLAlchemy модели, репозитории
├── backtesting/     # Labeling и бэктест
├── delivery/
│   └── telegram/    # Telegram UI
└── app/             # Точка входа, композиция
```

## Лицензия

MIT

