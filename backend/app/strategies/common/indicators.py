"""Pure indicator maths shared by the strategies.

Every function returns a list aligned with its input. Element i uses only elements 0..i, so no
value can depend on a later bar. RSI and Bollinger Bands are not here on purpose: they are reused
from app.strategy.rsi_bollinger so the project keeps one implementation of each.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Sequence

Series = list[float | None]


def sma(values: Sequence[float], period: int) -> Series:
    out: Series = [None] * len(values)
    for i in range(period - 1, len(values)):
        out[i] = sum(values[i + 1 - period : i + 1]) / period
    return out


def ema(values: Sequence[float | None], period: int) -> Series:
    """EMA with alpha 2/(n+1), seeded with the SMA of the first n available values."""
    out: Series = [None] * len(values)
    first = next((i for i, v in enumerate(values) if v is not None), len(values))
    seed_at = first + period - 1
    if seed_at >= len(values):
        return out
    current = sum(values[first : seed_at + 1]) / period  # type: ignore[arg-type]
    out[seed_at] = current
    alpha = 2.0 / (period + 1)
    for i in range(seed_at + 1, len(values)):
        current += alpha * (values[i] - current)  # type: ignore[operator]
        out[i] = current
    return out


def wilder(values: Sequence[float | None], period: int) -> Series:
    """Wilder smoothing: simple average first, then (previous * (n-1) + value) / n."""
    out: Series = [None] * len(values)
    first = next((i for i, v in enumerate(values) if v is not None), len(values))
    seed_at = first + period - 1
    if seed_at >= len(values):
        return out
    current = sum(values[first : seed_at + 1]) / period  # type: ignore[arg-type]
    out[seed_at] = current
    for i in range(seed_at + 1, len(values)):
        current = (current * (period - 1) + values[i]) / period  # type: ignore[operator]
        out[i] = current
    return out


def true_range(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float]) -> Series:
    """True range. The first bar has no previous close, so it has no true range."""
    out: Series = [None] * len(closes)
    for i in range(1, len(closes)):
        previous = closes[i - 1]
        out[i] = max(highs[i] - lows[i], abs(highs[i] - previous), abs(lows[i] - previous))
    return out


def _rolling(values: Sequence[float], period: int, keep_left) -> Series:
    out: Series = [None] * len(values)
    window: deque[int] = deque()
    for i, value in enumerate(values):
        while window and not keep_left(values[window[-1]], value):
            window.pop()
        window.append(i)
        if window[0] <= i - period:
            window.popleft()
        if i >= period - 1:
            out[i] = values[window[0]]
    return out


def rolling_max(values: Sequence[float], period: int) -> Series:
    return _rolling(values, period, lambda old, new: old > new)


def rolling_min(values: Sequence[float], period: int) -> Series:
    return _rolling(values, period, lambda old, new: old < new)


def shift(values: Series, periods: int = 1) -> Series:
    """Move values later in time, so element i holds what was known `periods` bars earlier."""
    return ([None] * periods + list(values))[: len(values)]
