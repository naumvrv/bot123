"""
Валидатор команд.

Проверяет корректность команд перед выполнением.
"""
from __future__ import annotations

from src.app.services.dto import UserCommand
from src.config import get_logger

logger = get_logger(__name__)


class CommandValidator:
    """Валидатор команд пользователя."""

    VALID_COMMANDS = {
        "start",
        "menu",
        "scan",
        "scan_pair",
        "settings",
        "mode",
        "my_stats",
        "watchlist",
        "subscriptions",
        "help",
        "analysis_mode",
    }

    @classmethod
    def validate_command(cls, command: str) -> str:
        """
        Валидировать имя команды.
        
        Args:
            command: имя команды
            
        Returns:
            Валидированное имя команды
            
        Raises:
            ValueError: если команда некорректна
        """
        if not isinstance(command, str):
            raise ValueError(f"Команда должна быть строкой, получено: {type(command)}")
        
        command = command.strip().lower()
        
        # Убираем префикс / если есть
        if command.startswith("/"):
            command = command[1:]
        
        if not command:
            raise ValueError("Команда не может быть пустой")
        
        if command not in cls.VALID_COMMANDS:
            raise ValueError(f"Некорректная команда: {command}")
        
        return command

    @classmethod
    def validate_user_command(cls, user_command: UserCommand) -> UserCommand:
        """
        Валидировать команду пользователя.
        
        Args:
            user_command: команда пользователя
            
        Returns:
            Валидированная команда
            
        Raises:
            ValueError: если команда некорректна
        """
        # Валидация имени команды
        user_command.command = cls.validate_command(user_command.command)
        
        # Валидация user_id
        if not isinstance(user_command.user_id, int) or user_command.user_id <= 0:
            raise ValueError(f"Некорректный user_id: {user_command.user_id}")
        
        # Валидация params
        if not isinstance(user_command.params, dict):
            raise ValueError(f"params должен быть словарем, получено: {type(user_command.params)}")
        
        return user_command


