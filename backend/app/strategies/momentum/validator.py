from __future__ import annotations

from app.strategies.momentum.schemas import MomentumParams


def influence_bars(params: MomentumParams) -> int:
    return max(params.long_months, params.volatility_months) * 22


def minimum_bars(params: MomentumParams) -> int:
    """About 20.5 NSE sessions a month; slightly low, and the calculator checks the exact dates."""
    return int(max(params.long_months, params.volatility_months) * 20.0)
