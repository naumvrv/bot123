"""
Data Snapshot — единая точка входа данных.

Все данные собираются один раз и передаются downstream
в виде immutable контракта MarketSnapshot.
"""
from src.level_up.data_snapshot.contracts import MarketSnapshot
from src.level_up.data_snapshot.builder import MarketSnapshotBuilder

__all__ = [
    "MarketSnapshot",
    "MarketSnapshotBuilder",
]

