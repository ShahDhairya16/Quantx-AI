"""Runs a strategy over a universe in the background and stores the result."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections import Counter
from datetime import date, timedelta
from typing import Any

from app.db import DatabaseError
from app.market_data import Bar, MarketDataError, MarketDataProvider
from app.strategies.common import repository
from app.strategies.common.base import StockResult, StrategyParams, StrategyService, rank
from app.strategies.common.calendar import latest_expected_session, nse_holidays
from app.strategies.common.price_service import HISTORY_DAYS, PriceService, load_bars, upsert_instruments
from app.strategies.common.universe import UniverseService
from app.strategies.common.validation import InsufficientDataError

logger = logging.getLogger(__name__)


def market_date_of(series: dict[Any, list[Bar]]) -> date | None:
    """Latest date on which at least half the stocks traded, so one early file cannot move it."""
    lasts = Counter(bars[-1].date for bars in series.values() if bars)
    total, seen = sum(lasts.values()), 0
    for day in sorted(lasts, reverse=True):
        seen += lasts[day]
        if seen * 2 >= total:
            return day
    return None


def history_window(market_date: date) -> date:
    return market_date - timedelta(days=HISTORY_DAYS)


def evaluate_universe(
    strategy: StrategyService, params: StrategyParams, members: list[dict[str, str]],
    instruments: dict[str, int], series: dict[int, list[Bar]], market_date: date, sync_errors: dict[str, str],
) -> tuple[list[StockResult], list[dict[str, str]]]:
    """Rank every usable stock and explain every other one. Pure, so reports can repeat it exactly."""
    start = history_window(market_date)
    results, errors = [], []
    for member in members:
        symbol = member["symbol"]
        bars = [bar for bar in series.get(instruments[symbol], []) if start <= bar.date <= market_date]
        try:
            if not bars and symbol in sync_errors:
                raise InsufficientDataError(sync_errors[symbol])
            results.append(strategy.evaluate(symbol, member["company"], bars, params, market_date))
        except InsufficientDataError as exc:
            reason = str(exc)
            if symbol in sync_errors and sync_errors[symbol] not in reason:
                reason += f" ({sync_errors[symbol]})"
            errors.append({"symbol": symbol, "error": reason})
    return rank(results), errors


class StrategyRunner:
    def __init__(self, provider: MarketDataProvider) -> None:
        self.prices = PriceService(provider)
        self.universes = UniverseService(provider)
        self._tasks: set[asyncio.Task] = set()
        self._start_lock = asyncio.Lock()

    async def start(
        self, strategy: StrategyService, params: StrategyParams, universe: str, as_of: date | None,
        user: int | None, force: bool,
    ) -> tuple[dict[str, Any], bool]:
        """Returns (execution, reused). Identical work already running or stored is not repeated."""
        parameters = params.model_dump()
        async with self._start_lock:
            await asyncio.to_thread(repository.fail_interrupted)
            running = await asyncio.to_thread(repository.find_running, strategy, universe, parameters, as_of)
            if running:
                return running, True
            if not force:
                holidays = await asyncio.to_thread(nse_holidays)
                expected = latest_expected_session(holidays=holidays)
                stored = await asyncio.to_thread(
                    repository.find_reusable, strategy, universe, parameters,
                    min(as_of, expected) if as_of else expected, self.prices.adjusted, user,
                )
                if stored and not stored["failed_stocks"]:
                    return stored, True
            uid = str(uuid.uuid4())
            execution_id = await asyncio.to_thread(
                repository.create_execution, strategy, uid, user, universe, parameters, as_of, self.prices.adjusted
            )
        task = asyncio.create_task(self._run(strategy, params, universe, as_of, execution_id))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return await asyncio.to_thread(repository.get_execution, strategy, uid), False

    async def _run(self, strategy, params, universe_name: str, as_of: date | None, execution_id: int) -> None:
        try:
            universe = await self.universes.get(universe_name)
            total = len(universe.members)
            await asyncio.to_thread(repository.update_progress, execution_id, 0, total, universe.source)
            instruments = await asyncio.to_thread(upsert_instruments, universe.members)
            end = as_of or date.today()
            start = history_window(end) - timedelta(days=15)
            progress: asyncio.Queue[int | None] = asyncio.Queue()

            async def report_progress() -> None:
                while (count := await progress.get()) is not None:
                    await asyncio.to_thread(repository.update_progress, execution_id, count, total, universe.source)

            reporter = asyncio.create_task(report_progress())
            try:
                sync_errors = await self.prices.sync(instruments, start, progress.put_nowait)
            finally:
                progress.put_nowait(None)
                await reporter
            await asyncio.to_thread(
                self._calculate, strategy, params, universe.members, instruments, start, end, sync_errors, execution_id
            )
        except (MarketDataError, DatabaseError) as exc:
            await self._fail(execution_id, str(exc))
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Strategy run %s failed", execution_id)
            await self._fail(execution_id, "Unexpected error while calculating. See the server log.")

    @staticmethod
    def _calculate(strategy, params, members, instruments, start, end, sync_errors, execution_id) -> None:
        series = load_bars(list(instruments.values()), start, end)
        market_date = market_date_of(series)
        if market_date is None:
            stocks = [{"symbol": symbol, "error": error} for symbol, error in sync_errors.items()]
            reason = stocks[0]["error"] if stocks else "No daily prices are stored for this date"
            repository.fail_execution(execution_id, f"No prices available. {reason}", stocks)
            return
        ranked, errors = evaluate_universe(strategy, params, members, instruments, series, market_date, sync_errors)
        if not ranked:
            repository.fail_execution(
                execution_id, f"No stock could be calculated. First reason: {errors[0]['error']}", errors
            )
            return
        is_default = params.model_dump() == strategy.params_model().model_dump()
        repository.complete_execution(strategy, execution_id, ranked, instruments, errors, market_date, is_default)

    @staticmethod
    async def _fail(execution_id: int, message: str) -> None:
        try:
            await asyncio.to_thread(repository.fail_execution, execution_id, message)
        except DatabaseError:
            logger.error("Could not record the failure of run %s: %s", execution_id, message)

    async def stock_bars(self, symbol: str, company: str, start: date, end: date) -> tuple[int, list[Bar]]:
        """Stored bars for one stock, fetching them first if needed."""
        instruments = await asyncio.to_thread(upsert_instruments, [{"symbol": symbol, "company": company}])
        errors = await self.prices.sync(instruments, start, until=end)
        instrument_id = instruments[symbol]
        bars = (await asyncio.to_thread(load_bars, [instrument_id], start, end))[instrument_id]
        if not bars:
            raise MarketDataError(errors.get(symbol) or f"No daily prices found for {symbol}")
        return instrument_id, bars

    async def close(self) -> None:
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
