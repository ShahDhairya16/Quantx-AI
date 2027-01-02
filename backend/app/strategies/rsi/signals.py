from __future__ import annotations

from app.strategies.common.base import BEARISH, BULLISH, NEUTRAL, Row, mark
from app.strategies.rsi.schemas import RsiParams


def apply_signals(rows: list[Row], params: RsiParams) -> list[Row]:
    for row in rows:
        value = row["average_rsi"]
        if value is None:
            continue
        if value > params.bullish_above:
            mark(row, BULLISH, "Strong average RSI", enter=True)
        elif value < params.bearish_below:
            mark(row, BEARISH, "Weak average RSI", exit=True)
        else:
            mark(row, NEUTRAL, "Average RSI in the middle range")
    return rows
