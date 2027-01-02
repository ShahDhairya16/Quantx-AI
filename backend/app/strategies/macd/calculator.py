from __future__ import annotations

from app.market_data import Bar
from app.strategies.common.base import Row, base_row
from app.strategies.common.indicators import ema
from app.strategies.macd.schemas import MacdParams


def calculate(bars: list[Bar], params: MacdParams) -> list[Row]:
    closes = [bar.close for bar in bars]
    fast, slow = ema(closes, params.fast_period), ema(closes, params.slow_period)
    line = [None if f is None or s is None else f - s for f, s in zip(fast, slow)]
    signal = ema(line, params.signal_period)
    rows = []
    for i, bar in enumerate(bars):
        row = base_row(bar)
        row.update(
            ema_fast=fast[i], ema_slow=slow[i], macd=line[i], signal_line=signal[i],
            histogram=None if signal[i] is None else line[i] - signal[i],
        )
        rows.append(row)
    return rows
