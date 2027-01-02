from __future__ import annotations

from app.strategies.ema_crossover.schemas import EmaParams


def influence_bars(params: EmaParams) -> int:
    return params.trend_period * 5 // 2


def minimum_bars(params: EmaParams) -> int:
    """A quarter more than the trend EMA needs, so its seed has started to fade."""
    return params.trend_period + params.trend_period // 4
