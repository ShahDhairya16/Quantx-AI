from __future__ import annotations

from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from app.auth import get_current_user
from app.market_data import MarketDataError, MarketDataProvider

router = APIRouter(
    prefix="/api/v1/market",
    tags=["market data"],
    dependencies=[Depends(get_current_user)],
)
market_data = MarketDataProvider()


def _universe_name(value: str) -> str:
    normalized = value.upper().replace(" ", "")
    if normalized not in {"NIFTY50", "NIFTY200"}:
        raise HTTPException(status_code=422, detail="universe must be NIFTY50 or NIFTY200.")
    return normalized


def _price_payload(symbol: str, bar) -> dict:
    return {
        "symbol": symbol,
        "date": bar.date.isoformat(),
        "open": round(bar.open, 4),
        "high": round(bar.high, 4),
        "low": round(bar.low, 4),
        "close": round(bar.close, 4),
        "raw_close": round(bar.raw_close, 4),
        "adjusted_close": round(bar.close, 4) if bar.adjusted else None,
        "adjusted": bar.adjusted,
        "volume": bar.volume,
        "source": "TejHQ daily NSE data",
    }


@router.get("/universes/{universe}/stocks")
async def get_universe_stocks(universe: str) -> dict:
    name = _universe_name(universe)
    try:
        members = await market_data.universe(name)
    except MarketDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {
        "universe": name,
        "membership_mode": "current_constituents",
        "source": "NSE Indices constituent CSV",
        "count": len(members),
        "stocks": members,
    }


@router.get("/stocks/{symbol}/latest")
async def get_latest_close(symbol: str) -> dict:
    normalized = symbol.strip().upper()
    if not normalized:
        raise HTTPException(status_code=422, detail="symbol is required.")
    end = date.today()
    start = end - timedelta(days=20)
    try:
        bars = await market_data.daily_bars(normalized, start, end)
    except MarketDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    if not bars:
        raise HTTPException(status_code=404, detail=f"No recent daily price found for {normalized}.")
    latest = bars[-1]
    return {
        **_price_payload(normalized, latest),
        "requested_date": end.isoformat(),
        "latest_available": latest.date.isoformat() != end.isoformat(),
        "note": (
            "Latest available end-of-day close; it may be the previous trading session until TejHQ publishes today's bhavcopy."
            if latest.date.isoformat() != end.isoformat()
            else "Latest available end-of-day close."
        ),
    }


@router.get("/stocks/{symbol}/price")
async def get_close_on_date(
    symbol: str,
    trading_date: Annotated[date, Query(alias="date")],
) -> dict:
    normalized = symbol.strip().upper()
    if not normalized:
        raise HTTPException(status_code=422, detail="symbol is required.")
    try:
        bars = await market_data.daily_bars(normalized, trading_date, trading_date)
    except MarketDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    exact = next((bar for bar in bars if bar.date == trading_date), None)
    if exact is None:
        raise HTTPException(status_code=404, detail=f"No NSE daily bar for {normalized} on {trading_date}.")
    return _price_payload(normalized, exact)


@router.get("/universes/{universe}/prices")
async def get_universe_prices(
    universe: str,
    trading_date: Annotated[date, Query(alias="date")],
) -> dict:
    name = _universe_name(universe)
    try:
        members = await market_data.universe(name)
        snapshot = await market_data.snapshot(trading_date)
    except MarketDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    by_symbol = {str(row.get("symbol", "")).upper(): row for row in snapshot}
    prices = []
    missing = []
    for member in members:
        symbol = member["symbol"]
        row = by_symbol.get(symbol)
        if row is None:
            missing.append(symbol)
            continue
        prices.append(
            {
                "symbol": symbol,
                "company": member["company"],
                "date": trading_date.isoformat(),
                "open": row.get("open"),
                "high": row.get("high"),
                "low": row.get("low"),
                "close": row.get("close"),
                "raw_close": row.get("close"),
                "adjusted_close": None,
                "adjusted": False,
                "volume": row.get("volume"),
                "source": "TejHQ NSE full-market snapshot",
            }
        )
    if not prices:
        raise HTTPException(
            status_code=404,
            detail=f"No NSE snapshot rows found for {trading_date}; check that it was a trading day.",
        )
    return {
        "universe": name,
        "date": trading_date.isoformat(),
        "membership_mode": "current_constituents",
        "source": "TejHQ NSE snapshot filtered by current NSE Indices constituents",
        "count": len(prices),
        "expected_count": len(members),
        "missing_symbols": missing,
        "prices": prices,
    }
