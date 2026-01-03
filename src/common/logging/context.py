"""
Request/correlation ID tracking через contextvars.

Позволяет трассировать запросы через весь стек вызовов без явной передачи параметров.
"""
from __future__ import annotations

from contextvars import ContextVar
from contextlib import contextmanager
from typing import Generator
from uuid import uuid4

# Context variable для хранения request_id
request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


def get_request_id() -> str:
    """
    Получить текущий request_id из контекста.
    
    Returns:
        request_id или "-" если не установлен
    """
    return request_id_var.get()


@contextmanager
def bind_request_id(request_id: str | None = None) -> Generator[str, None, None]:
    """
    Context manager для установки request_id в контексте.
    
    Args:
        request_id: ID запроса (если None, генерируется автоматически)
        
    Yields:
        request_id который был установлен
        
    Example:
        with bind_request_id("tg:12345"):
            # Все логи внутри будут содержать request_id="tg:12345"
            logger.info("Processing request")
    """
    if request_id is None:
        request_id = str(uuid4())
    
    token = request_id_var.set(request_id)
    try:
        yield request_id
    finally:
        request_id_var.reset(token)

