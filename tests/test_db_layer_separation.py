"""
Тесты для проверки разделения слоёв архитектуры.

Проверяет, что:
1. Telegram слой не импортирует напрямую get_async_session и репозитории
2. Все DB-операции происходят через сервисный слой
"""
import ast
import os
from pathlib import Path


def test_telegram_handlers_no_direct_db_imports():
    """
    Проверяет, что handlers.py не импортирует get_async_session и репозитории напрямую.
    """
    handlers_path = Path("src/delivery/telegram/handlers.py")
    
    assert handlers_path.exists(), f"File not found: {handlers_path}"
    
    content = handlers_path.read_text(encoding="utf-8")
    
    # Проверяем отсутствие прямых импортов storage
    forbidden_patterns = [
        "from src.storage import",
        "from src.storage.database import",
        "from src.storage.repositories",
        "get_async_session",
        "UserRepository",
        "UserProfileRepository",
        "SignalRepository",
        "WatchlistRepository",
        "UserSignalActionRepository",
    ]
    
    for pattern in forbidden_patterns:
        assert pattern not in content, (
            f"handlers.py содержит запрещённый импорт/использование: '{pattern}'\n"
            f"Telegram слой должен использовать сервисы (src/app/services/*), а не БД напрямую"
        )


def test_telegram_handlers_uses_services():
    """
    Проверяет, что handlers.py использует сервисы.
    """
    handlers_path = Path("src/delivery/telegram/handlers.py")
    content = handlers_path.read_text(encoding="utf-8")
    
    # Должны быть импорты сервисов
    expected_services = [
        "ProfileService",
        "SignalService",
        "SettingsService",
        "UserService",
        "WatchlistService",
        "SubscriptionService",
        "ScanService",
        "StatsService",
    ]
    
    found_services = [s for s in expected_services if s in content]
    
    assert len(found_services) >= 5, (
        f"handlers.py должен использовать сервисы.\n"
        f"Найдено: {found_services}\n"
        f"Ожидается минимум 5 из: {expected_services}"
    )


def test_user_context_no_direct_db_heavy_usage():
    """
    Проверяет, что user_context.py не использует DB напрямую.
    
    Все операции должны идти через ProfileService.
    """
    context_path = Path("src/delivery/telegram/user_context.py")
    content = context_path.read_text(encoding="utf-8")
    
    # Должен использовать ProfileService
    assert "ProfileService" in content, (
        "user_context.py должен использовать ProfileService"
    )
    
    # Должен использовать GetProfileRequest
    assert "GetProfileRequest" in content, (
        "user_context.py должен использовать GetProfileRequest"
    )
    
    # Не должен импортировать get_async_session напрямую
    assert "from src.storage.database import get_async_session" not in content, (
        "user_context.py не должен импортировать get_async_session напрямую"
    )
    
    # Не должен импортировать репозитории
    assert "from src.storage.repositories" not in content, (
        "user_context.py не должен импортировать репозитории напрямую"
    )


def test_services_have_get_async_session():
    """
    Проверяет, что сервисы используют get_async_session.
    """
    services_dir = Path("src/app/services")
    
    service_files = list(services_dir.rglob("*_service.py"))
    
    for service_file in service_files:
        content = service_file.read_text(encoding="utf-8")
        
        # Пропускаем файлы без DB-операций
        if "get_async_session" not in content and "session" not in content.lower():
            continue
        
        # Если есть DB-операции, должен использовать get_async_session
        if "async with" in content and "session" in content.lower():
            assert "get_async_session" in content, (
                f"{service_file} использует session, но не импортирует get_async_session"
            )


def test_repositories_no_manual_commits():
    """
    Проверяет, что репозитории не делают manual commit/rollback.
    
    Все commit/rollback должны быть в get_async_session контекст менеджере.
    """
    repos_dir = Path("src/storage/repositories")
    
    for repo_file in repos_dir.glob("*.py"):
        if repo_file.name.startswith("__"):
            continue
            
        content = repo_file.read_text(encoding="utf-8")
        
        # Репозитории не должны коммитить
        assert "await self.session.commit()" not in content, (
            f"{repo_file} содержит await self.session.commit(). "
            f"Commit должен быть только в get_async_session() контекст менеджере."
        )
        
        assert "await self.session.rollback()" not in content or "IntegrityError" in content, (
            f"{repo_file} содержит await self.session.rollback() без обработки IntegrityError. "
            f"Rollback допускается только для идемпотентности при IntegrityError."
        )


def test_no_commits_in_app_services():
    """
    Проверяет, что сервисы не содержат явных commit/rollback.
    """
    services_dir = Path("src/app/services")
    
    for service_file in services_dir.rglob("*.py"):
        if service_file.name.startswith("__"):
            continue
            
        content = service_file.read_text(encoding="utf-8")
        
        # Не должно быть явных commit
        assert "await session.commit()" not in content, (
            f"{service_file} содержит await session.commit(). "
            f"Commit выполняется автоматически в get_async_session()."
        )


if __name__ == "__main__":
    # Для отладки можно запустить напрямую
    test_telegram_handlers_no_direct_db_imports()
    test_telegram_handlers_uses_services()
    test_user_context_no_direct_db_heavy_usage()
    test_services_have_get_async_session()
    test_repositories_no_manual_commits()
    test_no_commits_in_app_services()
    print("All tests passed!")

