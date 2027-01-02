from __future__ import annotations

from app.strategies.atr.schemas import AtrParams
from app.strategies.common.base import BEARISH, BULLISH, NEUTRAL, Row, mark


def apply_signals(rows: list[Row], params: AtrParams) -> list[Row]:
    for row in rows:
        high, low, expansion = row["previous_high"], row["previous_low"], row["expansion"]
        if high is None or expansion is None:
            continue
        confirmed = expansion >= params.expansion_multiple
        if row["close"] > high:
            if confirmed:
                mark(row, BULLISH, "Breakout above the previous high", enter=True)
            else:
                mark(row, NEUTRAL, "Above the previous high, volatility not confirmed")
        elif row["close"] < low:
            if confirmed:
                mark(row, BEARISH, "Breakdown below the previous low", exit=True)
            else:
                mark(row, NEUTRAL, "Below the previous low, volatility not confirmed")
        else:
            mark(row, NEUTRAL, "No breakout")
        _stops(row, params)
    return rows


def _stops(row: Row, params: AtrParams) -> None:
    """Levels for a short after a breakdown, otherwise for a long."""
    if row["direction"] == BEARISH:
        row["stop_loss"] = row["close"] + params.stop_multiple * row["atr"]
        row["trailing_stop"] = row["window_low"] + params.trailing_multiple * row["atr"]
    else:
        row["stop_loss"] = max(0.0, row["close"] - params.stop_multiple * row["atr"])
        row["trailing_stop"] = max(0.0, row["window_high"] - params.trailing_multiple * row["atr"])
