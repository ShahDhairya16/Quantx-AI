from __future__ import annotations

from app.market_data import Bar
from app.strategies.common.base import Row, base_row
from app.strategies.common.indicators import ema
from app.strategies.ema_crossover.schemas import EmaParams


def _distance(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None else (a / b - 1.0) * 100.0


def calculate(bars: list[Bar], params: EmaParams) -> list[Row]:
    closes = [bar.close for bar in bars]
    fast, slow, trend = (ema(closes, p) for p in (params.fast_period, params.slow_period, params.trend_period))
    rows = []
    for i, bar in enumerate(bars):
        row = base_row(bar)
        row.update(
            ema_fast=fast[i], ema_slow=slow[i], ema_trend=trend[i],
            fast_slow_gap=_distance(fast[i], slow[i]),
            slow_trend_gap=_distance(slow[i], trend[i]),
            price_trend_gap=_distance(bar.close, trend[i]),
            crossover="None",
        )
        rows.append(row)
    return rows
