from __future__ import annotations

from app.strategies.common.base import BEARISH, BULLISH, Row

CONFIRMATION_BONUS = 1.0


def score(row: Row) -> float | None:
    """Standard deviations below the mean, plus 1 for a confirmed buy and minus 1 for a confirmed sell.

    The most stretched-down stocks rank first and the most stretched-up last.
    """
    if row["percent_b"] is None:
        return None
    stretch = (row["middle"] - row["close"]) / row["std"]
    bonus = {BULLISH: CONFIRMATION_BONUS, BEARISH: -CONFIRMATION_BONUS}.get(row["direction"], 0.0)
    return stretch + bonus
