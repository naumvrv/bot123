"""
Контейнер зависимостей для Telegram delivery.

Содержит все stateful-компоненты, которые нужны Telegram handlers/middleware.
Создаётся один раз при старте приложения и передаётся явно.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from src.delivery.telegram.idempotency import IdempotencyManager
from src.delivery.telegram.rate_limiting import CommandRateLimiter
from src.delivery.telegram.state.state_machine import StateMachine
from src.delivery.telegram.state.state_manager import StateManager


@dataclass
class TelegramDeps:
    """
    Контейнер зависимостей для Telegram.
    
    Все компоненты создаются в bootstrap/Application и передаются сюда.
    """
    rate_limiter: CommandRateLimiter = field(default_factory=CommandRateLimiter)
    idempotency_manager: IdempotencyManager = field(default_factory=IdempotencyManager)
    state_manager: StateManager = field(default_factory=StateManager)


def create_telegram_deps() -> TelegramDeps:
    """
    Создать экземпляр зависимостей Telegram.
    
    Вызывается из bootstrap/Application.start().
    """
    state_machine = StateMachine()
    return TelegramDeps(
        rate_limiter=CommandRateLimiter(),
        idempotency_manager=IdempotencyManager(),
        state_manager=StateManager(state_machine=state_machine),
    )

