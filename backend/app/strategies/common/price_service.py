"""Shared historical prices: fetched from TejHQ once, stored raw in MySQL, reused by every strategy."""

from __future__ import annotations

import asyncio
import logging
import os
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from app.db import transaction
from app.market_data import Bar, MarketDataError, MarketDataProvider, TransientMarketDataError
from app.strategies.common.calendar import latest_expected_session, nse_holidays, sessions_between

logger = logging.getLogger(__name__)

# Calendar days of history behind each calculation. Fixed, so that recursive indicators (EMA,
# Wilder) start from the same bar whenever the same as-of date is calculated again.
HISTORY_DAYS = 1100
RECHECK_AFTER = timedelta(minutes=30)
OVERLAP_DAYS = 15
MAX_SNAPSHOT_DAYS = 10
MAX_ATTEMPTS = 4
ABORT_AFTER_FAILURES = 5
INTERVAL = "1D"

Progress = Callable[[int], None]


class _Pacer:
    """Spaces requests out so a universe sync stays under the provider's rate limit."""

    def __init__(self, per_second: float) -> None:
        self.gap = 1.0 / per_second
        self._next = 0.0

    async def wait(self) -> None:
        now = time.monotonic()
        slot = max(now, self._next)
        self._next = slot + self.gap
        if slot > now:
            await asyncio.sleep(slot - now)

    def hold(self, seconds: float) -> None:
        self._next = max(self._next, time.monotonic() + seconds)


def _requests_per_second(adjusted: bool) -> float:
    default = 4.0 if adjusted else 0.5
    try:
        value = float(os.getenv("TEJHQ_REQUESTS_PER_SECOND", "") or default)
    except ValueError:
        return default
    return value if 0 < value <= 50 else default


# ---------- storage (blocking; call through asyncio.to_thread) ----------

def upsert_instruments(members: list[dict[str, str]]) -> dict[str, int]:
    with transaction() as cursor:
        cursor.executemany(
            "INSERT INTO instruments (market, exchange_code, symbol, name, currency) "
            "VALUES ('INDIA', 'NSE', %s, %s, 'INR') ON DUPLICATE KEY UPDATE name = VALUES(name)",
            [(m["symbol"], m["company"][:160]) for m in members],
        )
        marks = ", ".join(["%s"] * len(members))
        cursor.execute(
            f"SELECT id, symbol FROM instruments WHERE exchange_code = 'NSE' AND symbol IN ({marks})",
            [m["symbol"] for m in members],
        )
        return {row["symbol"]: row["id"] for row in cursor.fetchall()}


def _load_states(ids: list[int]) -> dict[int, dict]:
    with transaction() as cursor:
        marks = ", ".join(["%s"] * len(ids))
        cursor.execute(f"SELECT * FROM price_sync_state WHERE instrument_id IN ({marks})", ids)
        return {row["instrument_id"]: row for row in cursor.fetchall()}


def _insert_bars(cursor, instrument_id: int, bars: list[Bar]) -> None:
    rows = []
    for bar in bars:
        factor = bar.close / bar.raw_close if bar.raw_close else 1.0
        rows.append(
            (
                instrument_id, INTERVAL, datetime(bar.date.year, bar.date.month, bar.date.day),
                round(bar.open / factor, 8), round(bar.high / factor, 8), round(bar.low / factor, 8),
                round(bar.raw_close, 8), bar.volume, round(factor, 12), "TEJHQ",
                "TEJHQ_ADJUSTED" if bar.adjusted else "RAW",
            )
        )
    cursor.executemany(
        "INSERT INTO market_candles (instrument_id, interval_code, timestamp_utc, open_price, high_price, low_price,"
        " close_price, volume, adj_factor, source, adjustment_version) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON DUPLICATE KEY UPDATE open_price = VALUES(open_price),"
        " high_price = VALUES(high_price), low_price = VALUES(low_price), close_price = VALUES(close_price),"
        " volume = VALUES(volume), adj_factor = VALUES(adj_factor), source = VALUES(source),"
        " adjustment_version = VALUES(adjustment_version)",
        rows,
    )


def _store(instrument_id: int, bars: list[Bar], requested_from: date, adjusted: bool, replace: bool) -> None:
    with transaction() as cursor:
        if replace:
            cursor.execute(
                "DELETE FROM market_candles WHERE instrument_id = %s AND interval_code = %s AND source = 'TEJHQ'",
                (instrument_id, INTERVAL),
            )
        if bars:
            _insert_bars(cursor, instrument_id, bars)
        _save_state(cursor, instrument_id, adjusted, requested_from, bars[-1].date if bars else None, None)


def _save_state(cursor, instrument_id: int, adjusted: bool, requested_from: date, last: date | None, error) -> None:
    cursor.execute(
        "INSERT INTO price_sync_state (instrument_id, adjusted, requested_from, last_bar_date, synced_at_utc, last_error)"
        " VALUES (%s, %s, %s, %s, %s, %s) ON DUPLICATE KEY UPDATE adjusted = VALUES(adjusted),"
        " requested_from = VALUES(requested_from),"
        " last_bar_date = COALESCE(VALUES(last_bar_date), last_bar_date),"
        " synced_at_utc = VALUES(synced_at_utc), last_error = VALUES(last_error)",
        (instrument_id, adjusted, requested_from, last, datetime.now(timezone.utc).replace(tzinfo=None), error),
    )


def load_bars(ids: list[int], start: date, end: date) -> dict[int, list[Bar]]:
    """Adjusted bars per instrument, rebuilt from the stored raw OHLCV and factor."""
    result: dict[int, list[Bar]] = defaultdict(list)
    if not ids:
        return result
    with transaction() as cursor:
        marks = ", ".join(["%s"] * len(ids))
        cursor.execute(
            "SELECT instrument_id, timestamp_utc, open_price, high_price, low_price, close_price, volume, adj_factor,"
            f" adjustment_version FROM market_candles WHERE instrument_id IN ({marks}) AND interval_code = %s"
            " AND source = 'TEJHQ' AND timestamp_utc BETWEEN %s AND %s ORDER BY instrument_id, timestamp_utc",
            [*ids, INTERVAL, start, end],
        )
        for row in cursor.fetchall():
            factor, raw = float(row["adj_factor"]), float(row["close_price"])
            result[row["instrument_id"]].append(
                Bar(
                    date=row["timestamp_utc"].date(),
                    open=float(row["open_price"]) * factor,
                    high=float(row["high_price"]) * factor,
                    low=float(row["low_price"]) * factor,
                    close=raw * factor,
                    volume=int(row["volume"] or 0),
                    raw_close=raw,
                    adjusted=row["adjustment_version"] == "TEJHQ_ADJUSTED",
                )
            )
    return result


def _history_changed(stored: list[Bar], fetched: list[Bar]) -> bool:
    """True when the provider revised bars already stored, e.g. a new split changed the factors."""
    known = {bar.date: bar for bar in stored}
    for bar in fetched:
        old = known.get(bar.date)
        if old and (abs(old.close - bar.close) > 1e-4 * bar.close or abs(old.raw_close - bar.raw_close) > 1e-4 * bar.raw_close):
            return True
    return False


def _snapshot_bar(row: dict, day: date) -> Bar | None:
    try:
        close = float(row["close"])
        return Bar(day, float(row["open"]), float(row["high"]), float(row["low"]), close,
                   int(float(row.get("volume") or 0)), close, False)
    except (KeyError, TypeError, ValueError):
        return None


@dataclass(frozen=True)
class _Plan:
    full: list[str]  # needs its whole history
    stale: list[str]  # needs only the latest sessions
    states: dict[int, dict]
    target: date
    holidays: frozenset[date]


class PriceService:
    def __init__(self, provider: MarketDataProvider) -> None:
        self.provider = provider
        self._sync_lock = asyncio.Lock()
        self._pacer = _Pacer(_requests_per_second(self.adjusted))

    @property
    def adjusted(self) -> bool:
        return self.provider.uses_adjusted_prices

    async def _with_retry(self, call):
        for attempt in range(1, MAX_ATTEMPTS + 1):
            await self._pacer.wait()
            try:
                return await call()
            except TransientMarketDataError as exc:
                if attempt == MAX_ATTEMPTS:
                    raise
                delay = exc.retry_after if exc.retry_after is not None else 2.0**attempt
                logger.info("TejHQ retry %s in %.0fs: %s", attempt, delay, exc)
                self._pacer.hold(delay + 0.5)

    async def sync(
        self, members: dict[str, int], start: date, progress: Progress | None = None, until: date | None = None
    ) -> dict[str, str]:
        """Bring stored prices up to the latest session, or to `until` when that is earlier.

        Returns {symbol: error} for failures. Only one sync fetches at a time; a second caller then
        finds the data already fresh. Callers whose data is already stored never wait.
        """
        report = progress or (lambda count: None)
        plan = await self._plan(members, start, until)
        if not plan.full and not plan.stale:
            report(len(members))
            return {}
        async with self._sync_lock:
            return await self._sync(members, start, report, await self._plan(members, start, until))

    async def _plan(self, members: dict[str, int], start: date, until: date | None) -> _Plan:
        holidays = await asyncio.to_thread(nse_holidays)
        target = latest_expected_session(holidays=holidays)
        if until:
            target = min(target, until)
        states = await asyncio.to_thread(_load_states, list(members.values()))
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        full: list[str] = []
        stale: list[str] = []
        for symbol, instrument_id in members.items():
            state = states.get(instrument_id)
            if state is None or bool(state["adjusted"]) != self.adjusted or state["requested_from"] > start:
                full.append(symbol)
            elif state["last_bar_date"] and state["last_bar_date"] >= target:
                continue
            elif now - state["synced_at_utc"] < RECHECK_AFTER:
                continue
            elif state["last_bar_date"] is None:
                full.append(symbol)
            else:
                stale.append(symbol)
        return _Plan(full, stale, states, target, holidays)

    async def _sync(self, members: dict[str, int], start: date, progress: Progress, plan: _Plan) -> dict[str, str]:
        full, stale, states, target, holidays = plan.full, plan.stale, plan.states, plan.target, plan.holidays
        adjusted = self.adjusted
        done = len(members) - len(full) - len(stale)
        progress(done)

        if stale and not adjusted:
            stale = await self._sync_by_snapshot(stale, members, states, target, holidays)
            done = len(members) - len(full) - len(stale)
            progress(done)

        errors: dict[str, str] = {}
        failures_in_a_row = 0
        last_error = ""
        # Sequential on purpose: the provider's rate limit, not latency, is the bottleneck.
        for symbol in full + stale:
            if failures_in_a_row >= ABORT_AFTER_FAILURES:
                errors[symbol] = "Skipped because the price provider kept failing: " + last_error
                continue
            instrument_id = members[symbol]
            state = states.get(instrument_id)
            since = min(start, state["requested_from"]) if state else start
            try:
                if symbol in stale:
                    await self._sync_incremental(symbol, instrument_id, state, target, since)
                else:
                    bars = await self._fetch(symbol, since)
                    if not bars:
                        raise MarketDataError(f"TejHQ has no daily bars for {symbol}")
                    await asyncio.to_thread(_store, instrument_id, bars, since, adjusted, True)
                failures_in_a_row = 0
            except MarketDataError as exc:
                last_error = errors[symbol] = str(exc)
                # An unknown symbol is that stock's problem, not a provider outage.
                failures_in_a_row += 0 if "no daily bars" in last_error else 1
            done += 1
            progress(done)
        return errors

    async def _fetch(self, symbol: str, start: date) -> list[Bar]:
        today = datetime.now(timezone.utc).date() + timedelta(days=1)
        return await self._with_retry(lambda: self.provider.daily_bars(symbol, start, today, use_cache=False))

    async def _sync_incremental(self, symbol: str, instrument_id: int, state: dict, target: date, since: date) -> None:
        overlap = state["last_bar_date"] - timedelta(days=OVERLAP_DAYS)
        fresh = await self._fetch(symbol, overlap)
        stored = (await asyncio.to_thread(load_bars, [instrument_id], overlap, target))[instrument_id]
        if _history_changed(stored, fresh):
            logger.info("%s history was revised by the provider; reloading it", symbol)
            fresh = await self._fetch(symbol, since)
            await asyncio.to_thread(_store, instrument_id, fresh, since, self.adjusted, True)
        else:
            await asyncio.to_thread(_store, instrument_id, fresh, since, self.adjusted, False)

    async def _sync_by_snapshot(self, symbols, members, states, target, holidays) -> list[str]:
        """Top up raw prices with one whole-market file per missing day. Returns symbols still stale."""
        oldest = min(states[members[s]]["last_bar_date"] for s in symbols)
        days = sessions_between(oldest, target, holidays)
        if not days or len(days) > MAX_SNAPSHOT_DAYS or len(days) >= len(symbols):
            return symbols
        found: dict[str, list[Bar]] = defaultdict(list)
        try:
            for day in days:
                rows = await self._with_retry(lambda day=day: self.provider.snapshot(day))
                for row in rows:
                    symbol = str(row.get("symbol", "")).upper()
                    if symbol in members and str(row.get("series", "EQ")) in {"EQ", "BE"}:
                        bar = _snapshot_bar(row, day)
                        if bar and bar.date > states[members[symbol]]["last_bar_date"]:
                            found[symbol].append(bar)
        except MarketDataError as exc:
            logger.info("Snapshot top-up unavailable, fetching per symbol: %s", exc)
            return symbols

        def save() -> None:
            for symbol in symbols:
                instrument_id = members[symbol]
                _store(instrument_id, found[symbol], states[instrument_id]["requested_from"], False, False)

        await asyncio.to_thread(save)
        return []
