from __future__ import annotations

from app.market_data import Bar
from app.strategies.atr.schemas import AtrParams
from app.strategies.common.base import Row, base_row
from app.strategies.common.indicators import rolling_max, rolling_min, shift, true_range, wilder


def calculate(bars: list[Bar], params: AtrParams) -> list[Row]:
    highs, lows, closes = ([getattr(bar, name) for bar in bars] for name in ("high", "low", "close"))
    ranges = true_range(highs, lows, closes)
    atr = wilder(ranges, params.atr_period)
    top, bottom = rolling_max(highs, params.breakout_lookback), rolling_min(lows, params.breakout_lookback)
    # Breakout levels exclude today's bar: they were known before today's session.
    previous_high, previous_low, previous_atr = shift(top), shift(bottom), shift(atr)
    rows = []
    for i, bar in enumerate(bars):
        row = base_row(bar)
        row.update(
            previous_close=closes[i - 1] if i else None,
            true_range=ranges[i],
            atr=atr[i],
            atr_percent=None if atr[i] is None else atr[i] / bar.close * 100.0,
            previous_high=previous_high[i],
            previous_low=previous_low[i],
            expansion=ranges[i] / previous_atr[i] if previous_atr[i] else None,
            stop_loss=None,
            trailing_stop=None,
            window_high=top[i],
            window_low=bottom[i],
        )
        rows.append(row)
    return rows
