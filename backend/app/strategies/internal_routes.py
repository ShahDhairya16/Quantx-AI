"""Internal calculation API under /internal/v1/strategies. Nothing here is stored.

These endpoints take the same bearer token as the public API. `calculate` and `signals` accept
either a symbol or a caller's own daily bars.
"""

import asyncio
from datetime import date, datetime, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, create_model, model_validator

from app.auth import get_current_user
from app.market_data import Bar
from app.strategies.common.base import StrategyService
from app.strategies.common.price_service import load_bars, upsert_instruments
from app.strategies.common.runner import evaluate_universe, history_window, market_date_of
from app.strategies.engine import backtest, describe_signals, jsonable, resolve_stock, rows_from_bars, runner, stock_rows
from app.strategies.registry import STRATEGIES
from app.strategies.routes import BacktestOptions, UniverseName, today_ist

router = APIRouter(prefix="/internal/v1/strategies", dependencies=[Depends(get_current_user)])
Price = Annotated[float, Field(gt=0, allow_inf_nan=False)]


class BarInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: date
    open: Price
    high: Price
    low: Price
    close: Price
    volume: int = Field(default=0, ge=0)


class CalculationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: str | None = Field(default=None, max_length=30, pattern=r"^[A-Za-z0-9&-]+$")
    bars: list[BarInput] | None = Field(default=None, max_length=5000, description="Adjusted daily bars.")
    as_of_date: date | None = None
    days: int = Field(default=120, ge=1, le=1000, description="Latest trading days to return.")

    @model_validator(mode="after")
    def one_source(self) -> "CalculationInput":
        if (self.symbol is None) == (self.bars is None):
            raise ValueError("Send either symbol or bars")
        return self


class RankInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    universe: UniverseName = "NIFTY50"
    as_of_date: date | None = None


async def _rows(strategy: StrategyService, request: Any):
    params = request.parameters
    end = request.as_of_date or today_ist()
    if request.bars is not None:
        bars = [Bar(b.date, b.open, b.high, b.low, b.close, b.volume, b.close, True) for b in request.bars if b.date <= end]
        return await asyncio.to_thread(rows_from_bars, strategy, params, bars, request.days)
    info = await resolve_stock(request.symbol)
    return await stock_rows(strategy, params, info["symbol"], info["company"], end, request.days)


def _add_routes(strategy: StrategyService) -> None:
    Params = strategy.params_model
    prefix = type(strategy).__name__
    parameters = (Params, Field(default_factory=Params))
    Calculate = create_model(f"{prefix}CalculateRequest", __base__=CalculationInput, parameters=parameters)
    Rank = create_model(f"{prefix}RankRequest", __base__=RankInput, parameters=parameters)
    Backtest = create_model(f"{prefix}InternalBacktestRequest", __base__=BacktestOptions, parameters=parameters)
    routes = APIRouter(prefix=f"/{strategy.key}", tags=[f"internal: {strategy.name}"])

    def header(params: Any) -> dict[str, Any]:
        return {"strategy": strategy.key, "parameters": params.model_dump(), "calculated_at": datetime.now(timezone.utc)}

    @routes.post("/calculate", summary=f"{strategy.name}: indicator values per day")
    async def calculate(request: Calculate) -> dict[str, Any]:  # type: ignore[valid-type]
        rows, warnings = await _rows(strategy, request)
        return jsonable({**header(request.parameters), "market_data_date": rows[-1]["date"], "warnings": warnings, "rows": rows})

    @routes.post("/signals", summary=f"{strategy.name}: latest signal and signal changes")
    async def signals(request: Calculate) -> dict[str, Any]:  # type: ignore[valid-type]
        rows, warnings = await _rows(strategy, request)
        last = rows[-1]
        return jsonable({
            **header(request.parameters), "market_data_date": last["date"], "warnings": warnings,
            "signal": last["direction"], "signal_label": last["label"], "score": last["score"],
            "history": describe_signals(rows),
        })

    @routes.post("/rank", summary=f"{strategy.name}: rank a universe from stored prices")
    async def rank_universe(request: Rank) -> dict[str, Any]:  # type: ignore[valid-type]
        universe = await runner.universes.get(request.universe)
        end = request.as_of_date or today_ist()

        def work() -> dict[str, Any]:
            instruments = upsert_instruments(universe.members)
            series = load_bars(list(instruments.values()), history_window(end), end)
            market_date = market_date_of(series)
            if market_date is None:
                raise HTTPException(status_code=409, detail="No stored prices for this universe yet. Run a strategy first.")
            ranked, errors = evaluate_universe(
                strategy, request.parameters, universe.members, instruments, series, market_date, {}
            )
            keys = [c.key for c in strategy.columns]
            return {
                "market_data_date": market_date, "failures": errors,
                "results": [
                    {"rank": n, "symbol": r.symbol, "company": r.company, "price": r.row["close"], "score": r.score,
                     "signal": r.row["direction"], "signal_label": r.row["label"], "metrics": {k: r.row[k] for k in keys}}
                    for n, r in enumerate(ranked, start=1)
                ],
            }

        return jsonable({**header(request.parameters), "universe": universe.name, **await asyncio.to_thread(work)})

    @routes.post("/backtest", summary=f"{strategy.name}: simulate one stock")
    async def backtest_route(request: Backtest) -> dict[str, Any]:  # type: ignore[valid-type]
        return jsonable(await backtest(
            strategy, request.parameters, request.symbol, request.start_date, request.end_date, request.costs
        ))

    router.include_router(routes)


for _strategy in STRATEGIES.values():
    _add_routes(_strategy)
