from __future__ import annotations

from app.strategies.macd.schemas import MacdParams


def influence_bars(params: MacdParams) -> int:
    return params.slow_period * 6


def minimum_bars(params: MacdParams) -> int:
    """Three slow periods, so the EMA seed no longer dominates, plus the signal line."""
    return params.slow_period * 3 + params.signal_period
