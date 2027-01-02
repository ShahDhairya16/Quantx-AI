"""Work shared by the public and internal strategy routes."""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta
from typing import Any

from fastapi import HTTPException

from app.market_data import Bar, MarketDataError, MarketDataProvider
from app.strategies.common import repository
from app.strategies.common.backtest import BacktestCosts, run_backtest
from app.strategies.common.base import Row, StrategyParams, StrategyService, signal_history
from app.strategies.common.price_service import HISTORY_DAYS
from app.strategies.common.runner import StrategyRunner
from app.strategies.common.validation import InsufficientDataError, check_usable, clean_bars

runner = StrategyRunner(MarketDataProvider())


def jsonable(value: Any) -> Any:
    """ISO dates and floats rounded to 6 places."""
    if isinstance(value, float):
        return round(value, 6)
    if isinstance(value, datetime):
        return value.isoformat() + ("Z" if value.tzinfo is None else "")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    return value


def describe_columns(strategy: StrategyService, params: StrategyParams) -> list[dict[str, Any]]:
    return [
        {"key": c.key, "label": c.label, "kind": c.kind, "in_table": c.in_table}
        for c in strategy.resolved_columns(params)
    ]


def describe_signals(rows: list[Row], limit: int = 50) -> list[dict[str, Any]]:
    return [
        {"date": row["date"], "close": row["close"], "signal": row["direction"], "signal_label": row["label"]}
        for row in signal_history(rows)[:limit]
    ]


async def resolve_stock(symbol: str) -> dict[str, str]:
    """Symbol and company for a stock this platform covers, or 404."""
    normalized = symbol.strip().upper()
    known = await asyncio.to_thread(repository.instrument, normalized)
    if known:
        return {"symbol": known["symbol"], "company": known["name"]}
    for name in ("NIFTY50", "NIFTY200"):
        try:
            universe = await runner.universes.get(name)
        except MarketDataError:
            continue
        member = next((m for m in universe.members if m["symbol"] == normalized), None)
        if member:
            return member
    raise HTTPException(status_code=404, detail=f"{normalized} is not in the supported NIFTY 50 or NIFTY 200 universe.")


async def stock_rows(
    strategy: StrategyService, params: StrategyParams, symbol: str, company: str, end: date, days: int,
) -> tuple[list[Row], list[str]]:
    _, bars = await runner.stock_bars(symbol, company, end - timedelta(days=HISTORY_DAYS), end)
    return await asyncio.to_thread(rows_from_bars, strategy, params, bars, days)


def rows_from_bars(strategy: StrategyService, params: StrategyParams, bars: list[Bar], days: int) -> tuple[list[Row], list[str]]:
    cleaned = clean_bars(bars)
    check_usable(cleaned.bars, strategy.minimum_bars(params), influence=strategy.influence_bars(params))
    rows = strategy.build_rows(cleaned.bars, params, tail=days)
    for row in rows:
        row["score"] = strategy.score(row, params)
    return rows, cleaned.warnings


async def backtest(
    strategy: StrategyService, params: StrategyParams, symbol: str, start: date, end: date, costs: BacktestCosts,
) -> dict[str, Any]:
    stock = await resolve_stock(symbol)
    _, bars = await runner.stock_bars(stock["symbol"], stock["company"], start - timedelta(days=HISTORY_DAYS), end)

    def calculate() -> dict[str, Any]:
        cleaned = clean_bars(bars, end)
        # Any unadjusted split inside the test, or close enough before it to distort it, blocks the test.
        tested = sum(1 for bar in cleaned.bars if bar.date >= start)
        check_usable(cleaned.bars, strategy.minimum_bars(params) + 2, influence=tested + strategy.influence_bars(params))
        if cleaned.bars[-1].date < start:
            raise InsufficientDataError(f"No trading between {start} and {end}")
        result = run_backtest(strategy.build_rows(cleaned.bars, params), start, costs)
        warnings = list(cleaned.warnings)
        warm = sum(1 for bar in cleaned.bars if bar.date < start)
        if warm < strategy.minimum_bars(params):
            warnings.append(f"Only {warm} bars precede the start date, so the first signals appear later in the range.")
        return result | {"warnings": warnings}

    result = await asyncio.to_thread(calculate)
    return {
        "strategy": strategy.key, **stock, "start_date": start, "end_date": end,
        "adjusted_prices": runner.prices.adjusted, "parameters": params.model_dump(), **result,
        "disclaimer": (
            "A single-stock historical simulation on a stock that is in the index today, so survivorship bias applies. "
            "It does not show that the strategy is profitable."
        ),
    }
