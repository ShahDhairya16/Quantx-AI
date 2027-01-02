from __future__ import annotations

from app.strategies.common.base import BEARISH, BULLISH, NEUTRAL, Row, mark


def apply_signals(rows: list[Row]) -> list[Row]:
    previous: float | None = None
    for row in rows:
        histogram = row["histogram"]
        if histogram is None:
            continue
        above_zero = row["macd"] > 0
        if previous is not None and previous <= 0 < histogram:
            mark(row, BULLISH, "Bullish crossover", enter=True)
        elif previous is not None and previous >= 0 > histogram:
            mark(row, BEARISH, "Bearish crossover", exit=True)
        elif histogram > 0 and above_zero:
            mark(row, BULLISH, "Positive momentum")
        elif histogram < 0 and not above_zero:
            mark(row, BEARISH, "Negative momentum", exit=True)
        elif histogram > 0:
            mark(row, NEUTRAL, "Recovering, still below zero")
        else:
            mark(row, NEUTRAL, "Fading, still above zero", exit=histogram < 0)
        previous = histogram
    return rows
