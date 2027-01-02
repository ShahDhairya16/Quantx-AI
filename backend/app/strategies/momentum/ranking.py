from __future__ import annotations

from app.strategies.common.base import Row

MIN_VOLATILITY_PCT = 0.01


def score(row: Row) -> float | None:
    """[(short return / volatility) + (long return / volatility)] / 2."""
    volatility = row["volatility"]
    if row["return_short"] is None or row["return_long"] is None or volatility is None or volatility < MIN_VOLATILITY_PCT:
        return None
    return (row["return_short"] / volatility + row["return_long"] / volatility) / 2.0
