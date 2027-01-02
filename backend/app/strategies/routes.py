"""Public strategy API. Every strategy gets its own typed set of endpoints under /api/v1/strategies."""

import asyncio
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError, create_model, model_validator

from app.auth import get_current_user
from app.strategies.common import reports, repository
from app.strategies.common.backtest import BacktestCosts
from app.strategies.common.base import StrategyParams, StrategyService
from app.strategies.common.calendar import IST, market_status, nse_holidays
from app.strategies.common.price_service import HISTORY_DAYS, load_bars, upsert_instruments
from app.strategies.engine import backtest, describe_columns, describe_signals, jsonable, resolve_stock, runner, stock_rows
from app.strategies.registry import STRATEGIES

router = APIRouter(prefix="/api/v1/strategies", dependencies=[Depends(get_current_user)])
UniverseName = Literal["NIFTY50", "NIFTY200"]
Symbol = Annotated[str, Path(min_length=1, max_length=30, pattern=r"^[A-Za-z0-9&-]+$")]
ExecutionId = Annotated[str | None, Query(pattern=r"^[0-9a-f-]{36}$", description="Defaults to your latest completed run.")]
DISCLAIMER = "Technical rankings for education and research. They are not evidence of a profitable strategy."
EARLIEST_DATE = date(2010, 1, 1)


def current_user_id(user: Annotated[dict[str, str], Depends(get_current_user)]) -> int | None:
    return repository.user_id(user["email"])


UserId = Annotated[int | None, Depends(current_user_id)]


def today_ist() -> date:
    return datetime.now(timezone.utc).astimezone(IST).date()


class RunOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    universe: UniverseName = "NIFTY50"
    as_of_date: date | None = Field(default=None, description="Rank using only prices up to this date.")
    force: bool = Field(default=False, description="Recalculate even when an identical result is stored.")

    @model_validator(mode="after")
    def check_date(self) -> "RunOptions":
        if self.as_of_date and not EARLIEST_DATE <= self.as_of_date <= today_ist():
            raise ValueError(f"as_of_date must be between {EARLIEST_DATE} and today")
        return self


class BacktestOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: str = Field(min_length=1, max_length=30, pattern=r"^[A-Za-z0-9&-]+$")
    start_date: date
    end_date: date
    costs: BacktestCosts = Field(default_factory=BacktestCosts)

    @model_validator(mode="after")
    def check_range(self) -> "BacktestOptions":
        if self.start_date >= self.end_date:
            raise ValueError("start_date must be before end_date")
        if not EARLIEST_DATE <= self.start_date or self.end_date > today_ist():
            raise ValueError(f"Dates must be between {EARLIEST_DATE} and today")
        if (self.end_date - self.start_date).days > 3650:
            raise ValueError("Backtest range cannot exceed 10 years")
        return self


async def saved_params(strategy: StrategyService, user: int | None) -> tuple[StrategyParams, bool]:
    """(parameters, customised). A saved set that no longer validates falls back to the defaults."""
    stored = await asyncio.to_thread(repository.load_config, strategy, user)
    if stored is not None:
        try:
            return strategy.params_model(**stored), True
        except ValidationError:
            pass
    return strategy.params_model(), False


def execution_payload(run: dict[str, Any] | None) -> dict[str, Any] | None:
    if run is None:
        return None
    return {
        "execution_id": run["execution_uid"], "status": run["status"], "universe": run["universe"],
        "universe_source": run["universe_source"], "requested_as_of": run["requested_as_of"],
        "market_data_date": run["market_data_date"], "adjusted_prices": run["adjusted_prices"],
        "parameters": run["parameters"], "total_stocks": run["total_stocks"],
        "processed_stocks": run["processed_stocks"], "successful_stocks": run["successful_stocks"],
        "failed_stocks": run["failed_stocks"], "bullish": run["bullish_count"], "bearish": run["bearish_count"],
        "neutral": run["neutral_count"], "error": run["error_details"]["message"],
        "failures": run["error_details"]["stocks"], "started_at": run["started_at_utc"],
        "calculated_at": run["completed_at_utc"],
    }


async def find_execution(strategy: StrategyService, universe: str, user: int | None, uid: str | None) -> dict[str, Any] | None:
    if uid is None:
        return await asyncio.to_thread(repository.latest_execution, strategy, universe, user)
    run = await asyncio.to_thread(repository.get_execution, strategy, uid)
    if run is None:
        raise HTTPException(status_code=404, detail="This run does not exist for this strategy.")
    return run


async def completed_execution(strategy: StrategyService, universe: str, user: int | None, uid: str | None) -> dict[str, Any]:
    run = await find_execution(strategy, universe, user, uid)
    if run is None:
        raise HTTPException(status_code=404, detail=f"{strategy.name} has no results for {universe} yet. Run the strategy first.")
    if run["status"] != "COMPLETED":
        raise HTTPException(status_code=409, detail=f"This run is {run['status'].lower()}, so it has no results.")
    return run


async def market_block() -> dict[str, Any]:
    holidays = await asyncio.to_thread(nse_holidays)
    return {"status": market_status(holidays=holidays), "prices": "End of day", "adjusted_prices": runner.prices.adjusted}


@router.get("", tags=["strategies"], summary="All strategies with their latest results")
async def list_strategies(user: UserId, universe: UniverseName = "NIFTY50") -> dict[str, Any]:
    runs = await asyncio.gather(
        *(asyncio.to_thread(repository.latest_execution, strategy, universe, user) for strategy in STRATEGIES.values())
    )
    return jsonable({
        "universe": universe,
        "market": await market_block(),
        "disclaimer": DISCLAIMER,
        "strategies": [
            {"key": s.key, "name": s.name, "description": s.description, "latest": execution_payload(run)}
            for s, run in zip(STRATEGIES.values(), runs)
        ],
    })


def _add_routes(strategy: StrategyService) -> None:
    Params = strategy.params_model
    title = strategy.name
    prefix = type(strategy).__name__
    RunRequest = create_model(
        f"{prefix}RunRequest", __base__=RunOptions,
        parameters=(Params | None, Field(default=None, description="Defaults to your saved configuration.")),
    )
    BacktestRequest = create_model(
        f"{prefix}BacktestRequest", __base__=BacktestOptions,
        parameters=(Params | None, Field(default=None, description="Defaults to your saved configuration.")),
    )
    routes = APIRouter(prefix=f"/{strategy.key}", tags=[f"strategy: {title}"])

    @routes.get("", summary=f"{title}: overview, configuration and headline metrics")
    async def overview(user: UserId, universe: UniverseName = "NIFTY50") -> dict[str, Any]:
        params, customised = await saved_params(strategy, user)
        run = await find_execution(strategy, universe, user, None)
        metrics = None
        columns = describe_columns(strategy, params)
        if run:
            used = Params(**run["parameters"])
            columns = describe_columns(strategy, used)
            labels = {c["key"]: c for c in columns}
            _, rows = await asyncio.to_thread(repository.rankings, run["id"])
            averages = []
            for key in strategy.aggregates:
                values = [row["metrics"][key] for row in rows if row["metrics"].get(key) is not None]
                if values:
                    averages.append({"label": "Average " + labels[key]["label"], "kind": labels[key]["kind"],
                                     "value": sum(values) / len(values)})
            metrics = {"strongest": rows[0] if rows else None, "averages": averages}
        return jsonable({
            "key": strategy.key, "name": title, "description": strategy.description,
            "methodology": strategy.methodology, "score_label": strategy.score_label, "universe": universe,
            "market": await market_block(), "disclaimer": DISCLAIMER, "columns": columns,
            "configuration": {
                "parameters": params.model_dump(), "defaults": Params().model_dump(),
                "customised": customised, "schema": Params.model_json_schema()["properties"],
            },
            "latest": execution_payload(run), "metrics": metrics,
        })

    @routes.post("/run", summary=f"{title}: start a calculation", status_code=202,
                 responses={200: {"description": "An identical result was already stored."}})
    async def run_strategy(
        request: RunRequest, response: Response, user: UserId  # type: ignore[valid-type]
    ) -> dict[str, Any]:
        params = request.parameters or (await saved_params(strategy, user))[0]
        run, reused = await runner.start(strategy, params, request.universe, request.as_of_date, user, request.force)
        if run["status"] == "COMPLETED":
            response.status_code = 200
        return jsonable({**execution_payload(run), "reused": reused})

    @routes.get("/executions", summary=f"{title}: recent runs")
    async def executions(
        user: UserId, universe: UniverseName = "NIFTY50", limit: Annotated[int, Query(ge=1, le=100)] = 20
    ) -> dict[str, Any]:
        runs = await asyncio.to_thread(repository.list_executions, strategy, universe, limit)
        return jsonable({"universe": universe, "executions": [execution_payload(run) for run in runs]})

    @routes.get("/executions/{execution_id}", summary=f"{title}: status and progress of one run")
    async def execution(execution_id: Annotated[str, Path(pattern=r"^[0-9a-f-]{36}$")]) -> dict[str, Any]:
        return jsonable(execution_payload(await find_execution(strategy, "", None, execution_id)))

    @routes.get("/rankings", summary=f"{title}: ranked stocks")
    async def ranked(
        user: UserId,
        universe: UniverseName = "NIFTY50",
        execution_id: ExecutionId = None,
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=200)] = 25,
        sort: Annotated[str, Query(max_length=40, description="rank, score, symbol, company, price, signal or a column key")] = "rank",
        order: Literal["asc", "desc"] = "asc",
        search: Annotated[str, Query(max_length=60)] = "",
        signal: Literal["BULLISH", "BEARISH", "NEUTRAL"] | None = None,
    ) -> dict[str, Any]:
        run = await completed_execution(strategy, universe, user, execution_id)
        try:
            total, rows = await asyncio.to_thread(
                repository.rankings, run["id"], page=page, page_size=page_size, sort=sort, descending=order == "desc",
                search=search.strip(), signal=signal, metric_keys=tuple(c.key for c in strategy.columns),
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return jsonable({
            "execution": execution_payload(run), "score_label": strategy.score_label,
            "columns": describe_columns(strategy, Params(**run["parameters"])),
            "page": page, "page_size": page_size, "total": total, "pages": -(-total // page_size), "results": rows,
        })

    @routes.get("/stock/{symbol}", summary=f"{title}: one stock's prices, indicators and signal history")
    async def stock(
        symbol: Symbol, user: UserId, universe: UniverseName = "NIFTY50", execution_id: ExecutionId = None,
        days: Annotated[int, Query(ge=20, le=500, description="Trading days to return")] = 180,
    ) -> dict[str, Any]:
        info = await resolve_stock(symbol)
        run = await find_execution(strategy, universe, user, execution_id)
        if run and run["status"] != "COMPLETED":
            run = None
        if run:  # the same inputs as the ranking the user is looking at
            params, end = Params(**run["parameters"]), run["market_data_date"]
        else:
            params, end = (await saved_params(strategy, user))[0], today_ist()
        rows, warnings = await stock_rows(strategy, params, info["symbol"], info["company"], end, days)
        rank_row = None
        if run:
            _, found = await asyncio.to_thread(repository.rankings, run["id"])
            rank_row = next((row for row in found if row["symbol"] == info["symbol"]), None)
        keys = [c.key for c in strategy.columns]
        return jsonable({
            **info, "strategy": strategy.key, "score_label": strategy.score_label,
            "parameters": params.model_dump(), "columns": describe_columns(strategy, params),
            "price_overlays": strategy.price_overlays,
            "panels": [
                {"title": p.title, "lines": p.lines, "bars": p.bars, "zero": p.zero,
                 "guides": [{"label": Params.model_fields[g].title, "value": getattr(params, g)} for g in p.guides]}
                for p in strategy.panels
            ],
            "adjusted_prices": runner.prices.adjusted, "market_data_date": rows[-1]["date"],
            "calculated_at": datetime.now(timezone.utc), "rank": rank_row["rank"] if rank_row else None,
            "latest": {**{k: rows[-1][k] for k in keys}, "close": rows[-1]["close"], "score": rows[-1]["score"],
                       "signal": rows[-1]["direction"], "signal_label": rows[-1]["label"]},
            "signal_history": describe_signals(rows), "warnings": warnings,
            "series": [
                {k: row[k] for k in ("date", "open", "high", "low", "close", "volume", "score", *keys)} for row in rows
            ],
        })

    @routes.post("/backtest", summary=f"{title}: simulate one stock")
    async def run_backtest_route(request: BacktestRequest, user: UserId) -> dict[str, Any]:  # type: ignore[valid-type]
        params = request.parameters or (await saved_params(strategy, user))[0]
        return jsonable(await backtest(
            strategy, params, request.symbol, request.start_date, request.end_date, request.costs
        ))

    @routes.get("/config", summary=f"{title}: your parameters and the defaults")
    async def get_config(user: UserId) -> dict[str, Any]:
        params, customised = await saved_params(strategy, user)
        return {"parameters": params.model_dump(), "defaults": Params().model_dump(), "customised": customised}

    @routes.put("/config", summary=f"{title}: save your parameters")
    async def put_config(parameters: Params, user: UserId) -> dict[str, Any]:  # type: ignore[valid-type]
        if user is None:
            raise HTTPException(status_code=403, detail="This account no longer exists.")
        await asyncio.to_thread(repository.save_config, strategy, user, parameters.model_dump())
        return {"parameters": parameters.model_dump(), "defaults": Params().model_dump(), "customised": True}

    @routes.delete("/config", summary=f"{title}: go back to the default parameters")
    async def reset_config(user: UserId) -> dict[str, Any]:
        if user is not None:
            await asyncio.to_thread(repository.delete_config, strategy, user)
        defaults = Params().model_dump()
        return {"parameters": defaults, "defaults": defaults, "customised": False}

    @routes.get("/report", summary=f"{title}: download the full report", response_class=Response,
                responses={200: {"content": {reports.XLSX_TYPE: {}, "text/csv": {}}, "description": "The report file"}})
    async def report(
        user: UserId, universe: UniverseName = "NIFTY50", execution_id: ExecutionId = None,
        format: Literal["xlsx", "csv"] = "xlsx",
        days: Annotated[int | None, Query(ge=20, le=500, description="Trading days of history per stock")] = None,
    ) -> Response:
        run = await completed_execution(strategy, universe, user, execution_id)

        def build() -> tuple[bytes, str]:
            _, rows = repository.rankings(run["id"])
            members = [{"symbol": row["symbol"], "company": row["company"]} for row in rows]
            instruments = upsert_instruments(members)
            market_date = run["market_data_date"]
            series = load_bars(list(instruments.values()), market_date - timedelta(days=HISTORY_DAYS), market_date)
            data = reports.collect(
                strategy, Params(**run["parameters"]), run, members, instruments, series, days or strategy.report_days
            )
            content = reports.to_xlsx(data) if format == "xlsx" else reports.to_csv(data)
            name = reports.file_name(data, format)
            repository.record_report(run["id"], user, format, name, content)
            return content, name

        content, name = await asyncio.to_thread(build)
        return Response(
            content, media_type=reports.XLSX_TYPE if format == "xlsx" else reports.CSV_TYPE,
            headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"},
        )

    router.include_router(routes)


for _strategy in STRATEGIES.values():
    _add_routes(_strategy)
