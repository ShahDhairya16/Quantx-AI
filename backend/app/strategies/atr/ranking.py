from __future__ import annotations

from app.strategies.common.base import Row


def score(row: Row) -> float | None:
    """Close relative to the previous lookback high, in ATRs. Positive means a breakout."""
    if row["previous_high"] is None or not row["atr"]:
        return None
    return (row["close"] - row["previous_high"]) / row["atr"]
