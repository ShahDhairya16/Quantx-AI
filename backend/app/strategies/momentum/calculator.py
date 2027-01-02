from __future__ import annotations

import math
from bisect import bisect_right

from app.market_data import Bar
from app.strategies.common.base import Row, base_row
from app.strategies.common.calendar import months_before
from app.strategies.momentum.schemas import MomentumParams

# A base price older than this before the target date means the stock was not trading then.
MAX_BASE_AGE_DAYS = 12


def _base_index(dates: list, i: int, months: int) -> int | None:
    """Index of the last bar on or before the date `months` before bar i."""
    target = months_before(dates[i], months)
    j = bisect_right(dates, target) - 1
    if j < 0 or (target - dates[j]).days > MAX_BASE_AGE_DAYS:
        return None
    return j


def sample_deviation(values: list[float]) -> float:
    mean = math.fsum(values) / len(values)
    return math.sqrt(math.fsum((v - mean) ** 2 for v in values) / (len(values) - 1))


def calculate(bars: list[Bar], params: MomentumParams, tail: int | None) -> list[Row]:
    dates = [bar.date for bar in bars]
    closes = [bar.close for bar in bars]
    returns = [0.0] + [b / a - 1.0 for a, b in zip(closes, closes[1:])]
    first = 0 if tail is None else max(0, len(bars) - tail)
    rows = []
    for i in range(first, len(bars)):
        row = base_row(bars[i])
        short, long, start = (
            _base_index(dates, i, m) for m in (params.short_months, params.long_months, params.volatility_months)
        )
        window = returns[start + 1 : i + 1] if start is not None else []
        row.update(
            daily_return=returns[i] * 100.0 if i else None,
            return_short=None if short is None else (closes[i] / closes[short] - 1.0) * 100.0,
            return_long=None if long is None else (closes[i] / closes[long] - 1.0) * 100.0,
            volatility=(
                sample_deviation(window) * math.sqrt(params.trading_days_per_year) * 100.0 if len(window) > 20 else None
            ),
        )
        rows.append(row)
    return rows
