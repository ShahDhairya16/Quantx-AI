from __future__ import annotations

from app.strategies.atr.schemas import AtrParams


def influence_bars(params: AtrParams) -> int:
    return params.atr_period * 8


def minimum_bars(params: AtrParams) -> int:
    """Three ATR periods let Wilder smoothing settle; breakout levels need one extra bar."""
    return max(params.atr_period * 3, params.breakout_lookback) + 2
