from __future__ import annotations

from app.strategies.bollinger.schemas import BollingerParams


def minimum_bars(params: BollingerParams) -> int:
    """Enough bars for the bands plus the longest setup that can still affect today's signal."""
    return max(params.period, params.rsi_period + 1) + params.confirm_within + params.signal_valid_for
