from __future__ import annotations

from app.strategies.common.base import Row


def score(row: Row) -> float | None:
    """(channel position - 50) x volume ratio, with the ratio limited to 0.5-2.0.

    Channel position is 0 at the lower channel and 100 at the upper, and passes those on a breakout.
    """
    if row["channel_position"] is None:
        return None
    ratio = 1.0 if row["volume_ratio"] is None else min(2.0, max(0.5, row["volume_ratio"]))
    return (row["channel_position"] - 50.0) * ratio
