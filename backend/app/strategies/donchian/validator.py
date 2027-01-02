from __future__ import annotations

from app.strategies.donchian.schemas import DonchianParams


def minimum_bars(params: DonchianParams) -> int:
    return max(params.upper_period, params.lower_period, params.volume_period) + 1
