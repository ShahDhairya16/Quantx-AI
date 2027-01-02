from __future__ import annotations

from app.strategies.common.base import BEARISH, BULLISH, NEUTRAL, Row, mark


def apply_signals(rows: list[Row]) -> list[Row]:
    previous: float | None = None
    was_bullish = False
    for row in rows:
        gap = row["fast_slow_gap"]
        if gap is None:
            continue
        crossed_up = previous is not None and previous <= 0 < gap
        crossed_down = previous is not None and previous >= 0 > gap
        row["crossover"] = "Crossed above" if crossed_up else "Crossed below" if crossed_down else "None"
        previous = gap
        above = row["price_trend_gap"]
        if above is None:
            continue
        if gap > 0 and above > 0:
            mark(row, BULLISH, "Fast EMA crossed above slow" if crossed_up else "Uptrend", enter=not was_bullish)
        elif gap < 0 and above < 0:
            mark(row, BEARISH, "Fast EMA crossed below slow" if crossed_down else "Downtrend", exit=True)
        elif gap > 0:
            mark(row, NEUTRAL, "Fast above slow, price below trend EMA")
        else:
            mark(row, NEUTRAL, "Fast below slow, price above trend EMA", exit=gap < 0)
        was_bullish = row["direction"] == BULLISH
    return rows
