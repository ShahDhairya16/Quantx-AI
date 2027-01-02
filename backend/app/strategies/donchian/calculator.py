from __future__ import annotations

from app.market_data import Bar
from app.strategies.common.base import Row, base_row
from app.strategies.common.indicators import rolling_max, rolling_min, shift, sma
from app.strategies.donchian.schemas import DonchianParams


def _comparable_volume(bar: Bar) -> float:
    """Volume in today's share count, so a split does not look like a volume spike."""
    return bar.volume * bar.raw_close / bar.close


def calculate(bars: list[Bar], params: DonchianParams) -> list[Row]:
    # Channels and average volume stop at the previous session; today's bar is tested against them.
    upper = shift(rolling_max([bar.high for bar in bars], params.upper_period))
    lower = shift(rolling_min([bar.low for bar in bars], params.lower_period))
    volumes = [_comparable_volume(bar) for bar in bars]
    average = shift(sma(volumes, params.volume_period))
    rows = []
    for i, bar in enumerate(bars):
        row = base_row(bar)
        top, bottom = upper[i], lower[i]
        breakout = None
        if top is not None and bottom is not None:
            level = top if bar.close > top else bottom if bar.close < bottom else None
            breakout = 0.0 if level is None else (bar.close / level - 1.0) * 100.0
        row.update(
            upper=top,
            lower=bottom,
            channel_position=(
                (bar.close - bottom) / (top - bottom) * 100.0
                if top is not None and bottom is not None and top > bottom else None
            ),
            breakout_percent=breakout,
            average_volume=average[i],
            volume_ratio=volumes[i] / average[i] if average[i] and bar.volume > 0 else None,
            volume_confirmation="Unavailable",
        )
        rows.append(row)
    return rows
