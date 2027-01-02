from __future__ import annotations

from app.strategies.common.base import Row


def score(row: Row) -> float | None:
    """Mean of the three distances: fast over slow, slow over trend, price over trend (all %)."""
    gaps = (row["fast_slow_gap"], row["slow_trend_gap"], row["price_trend_gap"])
    return None if any(gap is None for gap in gaps) else sum(gaps) / 3.0
