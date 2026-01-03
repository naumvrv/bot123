# Запуск проекта Crypto Signal Bot

## Conda установлен по адресу: E:\conda

## Активация окружения

Для работы с проектом используйте conda-окружение `crypto-bot`:

```powershell
# В PowerShell
E:\conda\Scripts\conda.exe activate crypto-bot
```

Или через `conda run`:

```powershell
E:\conda\Scripts\conda.exe run -n crypto-bot python <script.py>
```

## Проверка установки

```powershell
# Проверка всех ML библиотек
E:\conda\Scripts\conda.exe run -n crypto-bot python -c "import lightgbm, xgboost, catboost, sklearn; print('Все ML библиотеки установлены')"

# Проверка зависимостей
cd C:\Users\Ruman\Desktop\bot
E:\conda\Scripts\conda.exe run -n crypto-bot pip check
```

## Запуск основных скриптов

### 1. Обучение модели

```powershell
cd C:\Users\Ruman\Desktop\bot
E:\conda\Scripts\conda.exe run -n crypto-bot python -m src.app.train
```

### 2. Запуск Telegram бота

```powershell
cd C:\Users\Ruman\Desktop\bot
E:\conda\Scripts\conda.exe run -n crypto-bot python -m src.app.main
```

### 3. Запуск сканера

```powershell
cd C:\Users\Ruman\Desktop\bot
E:\conda\Scripts\conda.exe run -n crypto-bot python -m src.app.scanner
```

## Установленные зависимости

Все обязательные зависимости установлены в окружении `crypto-bot`:

- ✅ ccxt (Exchange API)
- ✅ aiohttp, websockets (Async)
- ✅ pandas, numpy (Data)
- ✅ ta (Technical Analysis)
- ✅ lightgbm, xgboost, catboost, scikit-learn (ML)
- ✅ optuna (AutoML)
- ✅ sqlalchemy, psycopg2-binary, asyncpg, alembic (Database)
- ✅ python-telegram-bot (Telegram)
- ✅ loguru (Logging)
- ✅ prometheus-client (Monitoring)
- ✅ pydantic, python-dotenv (Config)

## Важно

- Используйте conda-окружение `crypto-bot` для запуска проекта
- Не используйте `.venv` - в нем отсутствует catboost
- Все команды запускайте через `E:\conda\Scripts\conda.exe run -n crypto-bot`

## Настройка окружения

Если нужно установить дополнительные пакеты:

```powershell
E:\conda\Scripts\conda.exe run -n crypto-bot pip install <package_name>
```

## Интерактивная работа

Для интерактивной работы в Python:

```powershell
E:\conda\Scripts\conda.exe activate crypto-bot
cd C:\Users\Ruman\Desktop\bot
python
```

```python
# В Python REPL
from src.strategy.ml_engine.model import MLSignalModel
from src.data.collectors.binance import BinanceCollector
# ... ваш код
```







