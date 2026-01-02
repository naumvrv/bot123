# Runbook — Запуск и эксплуатация

## Требования

- Python 3.11+
- PostgreSQL 14+
- VPS с доступом к биржам (Binance, Bybit, OKX)

## Локальный запуск

### 1. Клонирование и установка

```bash
git clone <repo>
cd telegrammbot

# Создание виртуального окружения
python -m venv .venv
source .venv/bin/activate

# Установка зависимостей
pip install -e ".[dev]"
```

### 2. Настройка окружения

```bash
cp env.example .env
nano .env
```

Заполните:
```env
# Database
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/crypto_bot

# Telegram
TELEGRAM_TOKEN=your_bot_token

# Exchange API Keys (optional, only for private endpoints)
BINANCE_API_KEY=
BINANCE_SECRET=
BYBIT_API_KEY=
BYBIT_SECRET=
OKX_API_KEY=
OKX_SECRET=
OKX_PASSPHRASE=
```

### 3. База данных

```bash
# Создать БД
createdb crypto_bot

# Применить миграции
alembic upgrade head
```

### 4. Обучение модели

```bash
python -m src.app.train \
    --exchange binance \
    --market spot \
    --timeframe 1h \
    --symbols BTC/USDT,ETH/USDT,SOL/USDT \
    --days 365 \
    --model-type lightgbm
```

Модель сохранится в `models/`.

### 5. Запуск бота

```bash
python -m src.app.main
```

## Запуск на VPS (Production)

### 1. Установка зависимостей

```bash
sudo apt update
sudo apt install -y python3.11 python3.11-venv postgresql nginx

# Создание пользователя
sudo useradd -m -s /bin/bash cryptobot
sudo su - cryptobot
```

### 2. Настройка проекта

```bash
git clone <repo> ~/bot
cd ~/bot
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e .

# Настройка окружения
cp env.example .env
nano .env
```

### 3. Systemd сервис

```bash
sudo nano /etc/systemd/system/cryptobot.service
```

```ini
[Unit]
Description=Crypto Signal Bot
After=network.target postgresql.service

[Service]
Type=simple
User=cryptobot
WorkingDirectory=/home/cryptobot/bot
Environment=PATH=/home/cryptobot/bot/.venv/bin
ExecStart=/home/cryptobot/bot/.venv/bin/python -m src.app.main
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable cryptobot
sudo systemctl start cryptobot
```

### 4. Логи

```bash
# Просмотр логов
journalctl -u cryptobot -f

# Логи приложения
tail -f ~/bot/logs/bot.log
```

## Обновление

```bash
cd ~/bot
git pull
source .venv/bin/activate
pip install -e .
alembic upgrade head
sudo systemctl restart cryptobot
```

## Переобучение модели

Рекомендуется выполнять еженедельно:

```bash
cd ~/bot
source .venv/bin/activate

# Остановить бота
sudo systemctl stop cryptobot

# Переобучить модель
python -m src.app.train --exchange binance --market spot --timeframe 1h --days 180

# Запустить бота
sudo systemctl start cryptobot
```

## Мониторинг

### Проверка статуса

```bash
sudo systemctl status cryptobot
```

### Проверка БД

```bash
psql -U user -d crypto_bot -c "SELECT COUNT(*) FROM signals;"
```

### Проверка бота

Отправьте `/menu` боту в Telegram.

## Troubleshooting

### Бот не отвечает

1. Проверить статус: `sudo systemctl status cryptobot`
2. Проверить логи: `journalctl -u cryptobot -n 100`
3. Проверить токен в `.env`
4. Перезапустить: `sudo systemctl restart cryptobot`

### Нет сигналов

1. Проверить, что модель обучена: `ls models/*.joblib`
2. Проверить логи на ошибки инференса
3. Проверить подключение к биржам

### Ошибки БД

1. Проверить PostgreSQL: `sudo systemctl status postgresql`
2. Проверить подключение: `psql -U user -d crypto_bot`
3. Проверить миграции: `alembic current`

### Rate limits биржи

1. Проверить логи на `429` ошибки
2. Уменьшить `top_n` в настройках
3. Увеличить интервалы сканирования

## Бэкап

### База данных

```bash
pg_dump -U user crypto_bot > backup_$(date +%Y%m%d).sql
```

### Модели

```bash
tar -czf models_backup_$(date +%Y%m%d).tar.gz models/
```

## Безопасность

- Не храните API ключи в репозитории
- Используйте read-only API ключи где возможно
- Ограничьте IP-адреса для API ключей на биржах
- Регулярно меняйте токен Telegram бота

