from __future__ import annotations

from app.strategies.common.base import Row


def score(row: Row) -> float | None:
    """(MACD line + histogram) as a percentage of price, so cheap and expensive stocks compare fairly."""
    if row["histogram"] is None:
        return None
    return (row["macd"] + row["histogram"]) / row["close"] * 100.0
