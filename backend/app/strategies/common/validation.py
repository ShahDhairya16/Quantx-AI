"""Price-history checks run before any strategy sees the data."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date

from app.market_data import Bar

MAX_GAP_DAYS = 12
# Raw prices open lower by about 17% after a 1:5 bonus and by 50% or more after most splits. Index
# stocks rarely gap down that far for other reasons, and leaving one out is safer than ranking it on
# a crash that never happened. Share consolidations push the price up, by at least double.
CORPORATE_ACTION_DROP = -0.15
CORPORATE_ACTION_RISE = 0.9


class InsufficientDataError(ValueError):
    """A stock cannot be calculated; the message says why."""


@dataclass
class CleanSeries:
    bars: list[Bar]
    warnings: list[str] = field(default_factory=list)


def clean_bars(bars: list[Bar], as_of: date | None = None) -> CleanSeries:
    """Sort, cut off after `as_of`, and drop duplicate or impossible bars."""
    by_date: dict[date, Bar] = {}
    duplicates = invalid = 0
    for bar in bars:
        if as_of and bar.date > as_of:
            continue
        prices = (bar.open, bar.high, bar.low, bar.close)
        if not all(math.isfinite(p) and p > 0 for p in prices):
            invalid += 1
            continue
        tolerance = bar.close * 1e-6
        if bar.high + tolerance < max(bar.open, bar.close, bar.low) or bar.low - tolerance > min(bar.open, bar.close):
            invalid += 1
            continue
        if bar.date in by_date:
            duplicates += 1
        by_date[bar.date] = bar
    ordered = [by_date[day] for day in sorted(by_date)]
    warnings = []
    if duplicates:
        warnings.append(f"{duplicates} duplicate bars removed")
    if invalid:
        warnings.append(f"{invalid} invalid bars removed")
    for previous, current in zip(ordered, ordered[1:]):
        if (current.date - previous.date).days > MAX_GAP_DAYS:
            warnings.append(f"No trading between {previous.date} and {current.date}")
    return CleanSeries(ordered, warnings)


def check_usable(bars: list[Bar], required: int, market_date: date | None = None, influence: int = 0) -> None:
    """Raise InsufficientDataError when the bars cannot support a calculation.

    `influence` is how many bars still noticeably affect the result, when more than `required`.
    """
    if len(bars) < required:
        raise InsufficientDataError(f"Needs {required} daily bars, only {len(bars)} available")
    if market_date and bars[-1].date != market_date:
        raise InsufficientDataError(f"No bar for {market_date}; last bar is {bars[-1].date}")
    window = bars[-max(required, influence):]
    for previous, current in zip(window, window[1:]):
        if current.adjusted:
            continue
        jump = current.open / previous.close - 1.0
        if jump < CORPORATE_ACTION_DROP or jump > CORPORATE_ACTION_RISE:
            raise InsufficientDataError(
                f"Unadjusted price moved {jump * 100:+.0f}% overnight on {current.date}, which looks like a split, "
                "bonus or demerger. Set TEJHQ_API_KEY to use adjusted prices"
            )
