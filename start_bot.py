"""Скрипт запуска бота с проверкой настроек."""
import sys
from pathlib import Path

from src.config import get_settings, setup_logging

def check_config():
    """Проверка конфигурации перед запуском."""
    settings = get_settings()
    
    print("=" * 70)
    print("ПРОВЕРКА КОНФИГУРАЦИИ")
    print("=" * 70)
    
    # Проверка Telegram токена
    if not settings.telegram_token or settings.telegram_token == "your_telegram_bot_token_here":
        print("\n[ERROR] TELEGRAM_TOKEN не установлен!")
        print("Установите токен в файле .env")
        return False
    else:
        print(f"\n[OK] TELEGRAM_TOKEN установлен")
    
    # Проверка базы данных
    print(f"[OK] DATABASE_URL: {settings.database_url}")
    
    # Проверка модели
    model_path = Path(settings.model_path)
    model_files = list(model_path.glob("*.joblib")) if model_path.exists() else []
    
    if model_files:
        latest_model = max(model_files, key=lambda p: p.stat().st_mtime)
        print(f"[OK] Модель найдена: {latest_model.name}")
    else:
        print(f"[WARNING] Модель не найдена в {model_path}")
        print("Бот будет работать, но сигналы генерироваться не будут.")
        print("Запустите обучение: python -m src.app.train")
    
    print("\n" + "=" * 70)
    return True

if __name__ == "__main__":
    if not check_config():
        sys.exit(1)
    
    print("\nЗапуск бота...")
    print("=" * 70)
    
    # Импортируем и запускаем
    from src.app.main import run
    run()






