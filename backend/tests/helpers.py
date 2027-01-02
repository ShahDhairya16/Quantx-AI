from __future__ import annotations

import math
import random
from datetime import date, timedelta

from app.market_data import Bar, MarketDataError, MarketDataProvider, TransientMarketDataError


def sessions(end: date, count: int) -> list[date]:
    days = []
    day = end
    while len(days) < count:
        if day.weekday() < 5:
            days.append(day)
        day -= timedelta(days=1)
    return days[::-1]


def make_bars(closes: list[float], end: date = date(2026, 12, 31), adjusted: bool = True, volume: int = 1000) -> list[Bar]:
    """Bars with a 1% range around the move from the previous close."""
    bars = []
    previous = closes[0]
    for day, close in zip(sessions(end, len(closes)), closes):
        bars.append(Bar(day, previous, max(previous, close) * 1.005, min(previous, close) * 0.995, close, volume, close, adjusted))
        previous = close
    return bars


def random_walk(seed: int, count: int = 760, start: float = 500.0, drift: float = 0.0003) -> list[float]:
    rng = random.Random(seed)
    values = [start]
    for _ in range(count - 1):
        values.append(values[-1] * math.exp(rng.gauss(drift, 0.015)))
    return values


class FakeProvider(MarketDataProvider):
    """Deterministic provider for API tests. Not used by the application."""

    def __init__(self, end: date, symbols: dict[str, int], api_key: str = "") -> None:
        super().__init__()
        self.api_key = api_key
        self.symbols = symbols
        self.end = end
        self.calls: list[str] = []
        self.snapshots: list[date] = []
        self.rate_limited_once: set[str] = set()
        self.universe_down = False
        self.split_factor = 1.0
        self.unknown: set[str] = set()

    async def universe(self, name: str):
        if self.universe_down:
            raise MarketDataError("NSE Indices is down")
        return [{"symbol": s, "company": f"{s} Limited"} for s in sorted(self.symbols)]

    def series(self, symbol: str) -> list[Bar]:
        full = make_bars(random_walk(self.symbols[symbol], 900), date(2027, 1, 29), adjusted=self.uses_adjusted_prices)
        if self.uses_adjusted_prices:
            f = self.split_factor
            full = [Bar(b.date, b.open * f, b.high * f, b.low * f, b.close * f, b.volume, b.raw_close, True) for b in full]
        return [b for b in full if b.date <= self.end]

    async def daily_bars(self, symbol: str, start: date, end: date, *, use_cache: bool = True):
        self.calls.append(symbol)
        if symbol in self.rate_limited_once:
            self.rate_limited_once.discard(symbol)
            raise TransientMarketDataError("rate limit", 0.0)
        if symbol in self.unknown:
            return []
        return [b for b in self.series(symbol) if start <= b.date <= end]

    async def snapshot(self, trading_date: date):
        self.snapshots.append(trading_date)
        rows = []
        for symbol in self.symbols:
            bar = next((b for b in self.series(symbol) if b.date == trading_date), None)
            if bar and symbol not in self.unknown:
                rows.append({"symbol": symbol, "series": "EQ", "open": bar.open, "high": bar.high, "low": bar.low,
                             "close": bar.close, "volume": bar.volume})
        return rows
