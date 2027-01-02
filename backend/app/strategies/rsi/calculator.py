"""Wilder RSI on a fixed window of closes, using the project's existing RSI implementation."""

from __future__ import annotations

from app.market_data import Bar
from app.strategies.common.base import Row, base_row
from app.strategies.rsi.schemas import RsiParams
from app.strategy.rsi_bollinger import StrategyParameters, calculate_indicators


def rsi_path(window: list[Bar], period: int) -> list[float | None]:
    """RSI for each bar of the window. A band period longer than the window skips the band maths."""
    settings = StrategyParameters(rsi_period=period, bb_period=len(window) + 1)
    return [row["rsi"] for row in calculate_indicators(window, settings)]


def _average(values: tuple[float | None, ...]) -> float | None:
    return None if any(v is None for v in values) else sum(values) / len(values)  # type: ignore[arg-type]


def _row(bar: Bar, values: tuple[float | None, ...]) -> Row:
    row = base_row(bar)
    row.update(rsi_short=values[0], rsi_medium=values[1], rsi_long=values[2], average_rsi=_average(values))
    return row


def _periods(params: RsiParams) -> tuple[int, int, int]:
    return params.short_period, params.medium_period, params.long_period


def rolling_rows(bars: list[Bar], params: RsiParams, tail: int | None) -> list[Row]:
    """Each row is what the ranking would have shown that day: its own trailing window of closes."""
    first = 0 if tail is None else max(0, len(bars) - tail)
    rows = []
    for i in range(first, len(bars)):
        window = bars[i + 1 - params.history_days : i + 1] if i + 1 >= params.history_days else []
        rows.append(_row(bars[i], tuple(rsi_path(window, p)[-1] if window else None for p in _periods(params))))
    return rows


def window_rows(bars: list[Bar], params: RsiParams) -> list[Row]:
    """The latest window bar by bar, ending at exactly the values used in the ranking."""
    window = bars[-params.history_days :]
    paths = [rsi_path(window, p) for p in _periods(params)]
    return [_row(bar, tuple(path[i] for path in paths)) for i, bar in enumerate(window)]
