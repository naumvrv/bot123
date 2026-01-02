# Deployment Guide

## Требования

### Системные требования

- **OS**: Linux (рекомендуется Ubuntu 22.04 / Arch Linux)
- **Python**: 3.11+
- **RAM**: минимум 4GB, рекомендуется 8GB+
- **Disk**: 10GB+ для данных и моделей
- **GPU (опционально)**: NVIDIA для deep learning моделей

### Зависимости

```bash
# Базовые
sudo pacman -S python python-pip postgresql  # Arch Linux
# или
sudo apt install python3.11 python3-pip postgresql  # Ubuntu

# PostgreSQL setup
sudo systemctl start postgresql
sudo -u postgres createuser -P crypto_bot
sudo -u postgres createdb -O crypto_bot crypto_bot_db
```

## Установка

### 1. Клонирование и настройка окружения

```bash
cd /home/vlad/Рабочий\ стол/telegrammbot

# Создание виртуального окружения
python -m venv .venv
source .venv/bin/activate

# Установка зависимостей
pip install -e ".[dev]"

# Для GPU поддержки (опционально)
pip install -e ".[gpu]"
```

### 2. Конфигурация

```bash
# Копируем пример конфигурации
cp env.example .env

# Редактируем
nano .env
```

Обязательные переменные:
```env
TELEGRAM_TOKEN=your_bot_token
DATABASE_URL=postgresql://crypto_bot:password@localhost:5432/crypto_bot_db
```

### 3. Миграции базы данных

```bash
alembic upgrade head
```

### 4. Обучение модели

```bash
python -m src.app.train \
    --exchange binance \
    --market spot \
    --timeframe 1h \
    --days 365 \
    --balance \
    --balance-strategy adaptive
```

### 5. Запуск бота

```bash
python -m src.app.main
```

## Docker Deployment

### Build

```bash
docker build -t crypto-bot:latest .
```

### Run with Docker Compose

```bash
docker-compose -f docker-compose.prod.yml up -d
```

### Мониторинг

- Prometheus: http://localhost:9090
- Grafana: http://localhost:3000 (admin/admin)

## Systemd Service

```ini
# /etc/systemd/system/crypto-bot.service
[Unit]
Description=Crypto Signal Bot
After=network.target postgresql.service

[Service]
Type=simple
User=vlad
WorkingDirectory=/home/vlad/Рабочий стол/telegrammbot
Environment=PATH=/home/vlad/Рабочий стол/telegrammbot/.venv/bin
ExecStart=/home/vlad/Рабочий стол/telegrammbot/.venv/bin/python -m src.app.main
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable crypto-bot
sudo systemctl start crypto-bot
```

## Обновление

```bash
cd /home/vlad/Рабочий\ стол/telegrammbot
git pull
source .venv/bin/activate
pip install -e .
alembic upgrade head
sudo systemctl restart crypto-bot
```

## Troubleshooting

### Бот не отвечает
1. Проверьте токен: `echo $TELEGRAM_TOKEN`
2. Проверьте логи: `journalctl -u crypto-bot -f`
3. Проверьте сеть: `curl https://api.telegram.org`

### Ошибки базы данных
1. Проверьте подключение: `psql $DATABASE_URL`
2. Примените миграции: `alembic upgrade head`

### Низкое качество сигналов
1. Проверьте метрики модели в логах
2. Запустите retrain с большим количеством данных
3. Проверьте баланс классов





