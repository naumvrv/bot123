"""
Приоритеты задач для scheduler.
"""
from __future__ import annotations

from enum import IntEnum


class TaskPriority(IntEnum):
    """
    Приоритет задачи.
    
    Меньшее значение = выше приоритет.
    """

    CRITICAL = 1  # Критичные задачи: сигналы, сканирование
    HIGH = 2      # Важные задачи: калибровка, outcome tracking
    NORMAL = 3    # Обычные задачи: watchlist scan
    LOW = 4       # Низкоприоритетные: cleanup, maintenance


