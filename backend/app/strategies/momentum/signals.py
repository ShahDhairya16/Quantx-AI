from __future__ import annotations

from app.strategies.common.base import BEARISH, BULLISH, NEUTRAL, Row, mark
from app.strategies.momentum.ranking import score


def apply_signals(rows: list[Row]) -> list[Row]:
    for row in rows:
        row["momentum_score"] = score(row)
        if row["momentum_score"] is None:
            continue
        if row["return_short"] > 0 and row["return_long"] > 0:
            mark(row, BULLISH, "Positive over both lookbacks", enter=True)
        elif row["return_short"] < 0 and row["return_long"] < 0:
            mark(row, BEARISH, "Negative over both lookbacks", exit=True)
        else:
            mark(row, NEUTRAL, "Lookbacks disagree")
    return rows
