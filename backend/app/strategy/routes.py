from __future__ import annotations

import asyncio
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

from app.auth import get_current_user
from app.market_data import MarketDataError, MarketDataProvider
from app.strategy.rsi_bollinger import StrategyParameters, backtest, scan_latest

router = APIRouter(prefix="/api/v1/strategy", tags=["strategy"], dependencies=[Depends(get_current_user)])
market_data = MarketDataProvider()
SCAN_CONCURRENCY = 8


class StrategySettings(BaseModel):
    rsi_period: int = Field(default=14, ge=2, le=50)
    rsi_oversold: float = Field(default=30.0, ge=5, le=45)
    rsi_exit: float = Field(default=50.0, ge=40, le=90)
    bb_period: int = Field(default=20, ge=5, le=100)
    bb_std: float = Field(default=2.0, ge=0.5, le=4)
    stop_loss_pct: float = Field(default=5.0, gt=0, le=25)
    cost_bps_per_side: float = Field(default=15.0, ge=0, le=200)
    slippage_bps_per_side: float = Field(default=5.0, ge=0, le=200)

    def to_engine(self) -> StrategyParameters:
        return StrategyParameters(**self.model_dump())


class ScanRequest(BaseModel):
    universe: Literal["NIFTY50", "NIFTY200"] = "NIFTY50"
    start_date: date = Field(default_factory=lambda: date.today() - timedelta(days=120))
    end_date: date = Field(default_factory=date.today)
    settings: StrategySettings = Field(default_factory=StrategySettings)

    @model_validator(mode="after")
    def validate_window(self) -> "ScanRequest":
        if self.start_date > self.end_date:
            raise ValueError("start_date must be on or before end_date")
        return self


class BacktestRequest(BaseModel):
    universe: Literal["NIFTY50", "NIFTY200"] = "NIFTY50"
    symbol: str = Field(min_length=1, max_length=30, pattern=r"^[A-Za-z0-9&-]+$")
    start_date: date
    end_date: date
    initial_capital: float = Field(default=1_000_000.0, gt=0, le=100_000_000)
    settings: StrategySettings = Field(default_factory=StrategySettings)

    @model_validator(mode="after")
    def validate_window(self) -> "BacktestRequest":
        if self.start_date > self.end_date:
            raise ValueError("start_date must be on or before end_date")
        if (self.end_date - self.start_date).days > 3650:
            raise ValueError("Backtest range cannot exceed 10 years")
        return self


@router.get("/universes")
async def list_universes() -> dict:
    result = []
    for name, label in (("NIFTY50", "NIFTY 50"), ("NIFTY200", "NIFTY 200")):
        try:
            members = await market_data.universe(name)
            result.append({"id": name, "name": label, "count": len(members), "available": True})
        except MarketDataError as exc:
            result.append({"id": name, "name": label, "count": 0, "available": False, "error": str(exc)})
    return {"source": "NSE Indices current constituent CSV", "universes": result}


@router.post("/rsi-bollinger/scan")
async def scan_strategy(request: ScanRequest) -> dict:
    try:
        members = await market_data.universe(request.universe)
    except MarketDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    warmup_start = request.start_date - timedelta(days=max(120, request.settings.bb_period * 4))
    semaphore = asyncio.Semaphore(SCAN_CONCURRENCY)

    async def scan_one(member: dict[str, str]) -> tuple[dict | None, dict | None]:
        symbol = member["symbol"]
        async with semaphore:
            try:
                bars = await market_data.daily_bars(symbol, warmup_start, request.end_date)
                snapshot = scan_latest(bars, request.settings.to_engine(), request.start_date, request.end_date)
                if snapshot is None:
                    return None, {"symbol": symbol, "error": "No daily bars in requested date range"}
                return {"symbol": symbol, "company": member["company"], **snapshot}, None
            except MarketDataError as exc:
                return None, {"symbol": symbol, "error": str(exc)}

    scanned = await asyncio.gather(*(scan_one(member) for member in members))
    results = [row for row, error in scanned if row is not None]
    errors = [error for row, error in scanned if error is not None]
    if not results and errors:
        raise HTTPException(status_code=502, detail=errors[0]["error"])

    results.sort(
        key=lambda row: (
            {"BUY": 0, "EXIT IF HELD": 1, "WAIT": 2}.get(row["signal"], 3),
            row["symbol"],
        )
    )
    return {
        "universe": request.universe,
        "universe_source": "Current constituent list from NSE Indices",
        "membership_mode": "current_constituents",
        "start_date": request.start_date.isoformat(),
        "end_date": request.end_date.isoformat(),
        "price_source": "TejHQ adjusted daily OHLCV" if market_data.uses_adjusted_prices else "TejHQ raw daily OHLCV",
        "adjusted_prices": market_data.uses_adjusted_prices,
        "request_count_estimate": len(members),
        "total_constituents": len(members),
        "scanned": len(results),
        "failed": len(errors),
        "failed_symbols": errors[:20],
        "survivorship_warning": (
            "This scan uses today's index members. Historical scans can contain survivorship bias "
            "when a company joined or left the index during the date range."
        ),
        "settings": request.settings.model_dump(),
        "results": results,
    }


@router.post("/rsi-bollinger/backtest")
async def backtest_strategy(request: BacktestRequest) -> dict:
    symbol = request.symbol.upper()
    try:
        members = await market_data.universe(request.universe)
    except MarketDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    member = next((item for item in members if item["symbol"] == symbol), None)
    if member is None:
        raise HTTPException(
            status_code=422,
            detail=f"{symbol} is not in the current {request.universe} constituent list.",
        )

    warmup_start = request.start_date - timedelta(days=max(120, request.settings.bb_period * 4))
    try:
        bars = await market_data.daily_bars(symbol, warmup_start, request.end_date)
    except MarketDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    if len(bars) < max(request.settings.rsi_period, request.settings.bb_period) + 2:
        raise HTTPException(status_code=422, detail=f"Not enough daily price history returned for {symbol}.")

    result = backtest(
        bars,
        request.settings.to_engine(),
        request.start_date,
        request.end_date,
        request.initial_capital,
    )
    return {
        "universe": request.universe,
        "symbol": symbol,
        "company": member["company"],
        "membership_mode": "current_constituents",
        "price_source": "TejHQ adjusted daily OHLCV" if market_data.uses_adjusted_prices else "TejHQ raw daily OHLCV",
        "adjusted_prices": market_data.uses_adjusted_prices,
        "survivorship_warning": (
            "This single-symbol test verifies membership against today's index. It does not model historical "
            "index membership and may have survivorship bias."
        ),
        "summary": result["summary"],
        "trades": result["trades"],
        "equity_curve": result["equity_curve"],
        "parameters": result["parameters"],
    }
