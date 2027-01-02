from __future__ import annotations

from app.strategies.common.base import Row


def score(row: Row) -> float | None:
    """(RSI short + RSI medium + RSI long) / 3."""
    return row["average_rsi"]
