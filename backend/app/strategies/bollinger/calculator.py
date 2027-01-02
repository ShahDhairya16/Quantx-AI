"""Band values come from the project's existing Bollinger and RSI implementation."""

from __future__ import annotations

from app.market_data import Bar
from app.strategies.bollinger.schemas import BollingerParams
from app.strategies.common.base import Row, base_row
from app.strategy.rsi_bollinger import StrategyParameters, calculate_indicators


def calculate(bars: list[Bar], params: BollingerParams) -> list[Row]:
    settings = StrategyParameters(rsi_period=params.rsi_period, bb_period=params.period, bb_std=params.std_dev)
    rows = []
    for bar, source in zip(bars, calculate_indicators(bars, settings)):
        row = base_row(bar)
        middle, upper, lower = source["middle"], source["upper"], source["lower"]
        row.update(
            middle=middle, upper=upper, lower=lower, rsi=source["rsi"],
            std=None, percent_b=None, bandwidth=None, to_lower=None, to_upper=None,
        )
        if middle is not None:
            width = upper - lower
            row["std"] = (upper - middle) / params.std_dev
            row["bandwidth"] = width / middle * 100.0
            # A flat price has no band width, so %B is undefined.
            row["percent_b"] = (bar.close - lower) / width * 100.0 if width > bar.close * 1e-9 else None
            row["to_lower"] = (bar.close / lower - 1.0) * 100.0 if lower > 0 else None
            row["to_upper"] = (upper / bar.close - 1.0) * 100.0
        rows.append(row)
    return rows
