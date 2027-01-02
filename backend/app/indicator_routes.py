from __future__ import annotations

from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from app.auth import get_current_user
from app.market_data import MarketDataError, MarketDataProvider
from app.strategy.rsi_bollinger import StrategyParameters, calculate_indicators

router = APIRouter(
    prefix="/api/v1/indicators",
    tags=["technical indicators"],
    dependencies=[Depends(get_current_user)],
)
market_data = MarketDataProvider()


def _date_window(start_date: date | None, end_date: date | None, period: int) -> tuple[date, date, date]:
    end = end_date or date.today()
    start = start_date or end - timedelta(days=90)
    if start > end:
        raise HTTPException(status_code=422, detail="start_date must be on or before end_date.")
    warmup_start = start - timedelta(days=max(120, period * 4))
    return start, end, warmup_start


@router.get("/rsi/{symbol}")
async def get_rsi(
    symbol: str,
    period: Annotated[int, Query(ge=2, le=100)] = 14,
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict:
    normalized = symbol.strip().upper()
    start, end, warmup = _date_window(start_date, end_date, period)
    try:
        bars = await market_data.daily_bars(normalized, warmup, end)
    except MarketDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    rows = calculate_indicators(bars, StrategyParameters(rsi_period=period))
    values = [
        {
            "date": row["bar"].date.isoformat(),
            "close": round(row["bar"].close, 4),
            "rsi": None if row["rsi"] is None else round(row["rsi"], 4),
        }
        for row in rows
        if start <= row["bar"].date <= end
    ]
    if not values:
        raise HTTPException(status_code=404, detail=f"No daily price history found for {normalized} in this date range.")
    return {
        "symbol": normalized,
        "indicator": "RSI",
        "period": period,
        "source": "TejHQ daily NSE data",
        "adjusted_prices": market_data.uses_adjusted_prices,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "latest": values[-1],
        "values": values,
    }


@router.get("/bollinger/{symbol}")
async def get_bollinger_bands(
    symbol: str,
    period: Annotated[int, Query(ge=2, le=200)] = 20,
    std_dev: Annotated[float, Query(gt=0, le=5)] = 2.0,
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict:
    normalized = symbol.strip().upper()
    start, end, warmup = _date_window(start_date, end_date, period)
    try:
        bars = await market_data.daily_bars(normalized, warmup, end)
    except MarketDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    params = StrategyParameters(bb_period=period, bb_std=std_dev)
    rows = calculate_indicators(bars, params)
    values = []
    for row in rows:
        bar = row["bar"]
        if not start <= bar.date <= end:
            continue
        middle, lower, upper = row["middle"], row["lower"], row["upper"]
        values.append(
            {
                "date": bar.date.isoformat(),
                "close": round(bar.close, 4),
                "middle": None if middle is None else round(middle, 4),
                "upper": None if upper is None else round(upper, 4),
                "lower": None if lower is None else round(lower, 4),
                "percent_b": (
                    None
                    if middle is None or upper is None or lower is None or upper == lower
                    else round((bar.close - lower) / (upper - lower) * 100.0, 4)
                ),
            }
        )
    if not values:
        raise HTTPException(status_code=404, detail=f"No daily price history found for {normalized} in this date range.")
    return {
        "symbol": normalized,
        "indicator": "Bollinger Bands",
        "period": period,
        "standard_deviations": std_dev,
        "source": "TejHQ daily NSE data",
        "adjusted_prices": market_data.uses_adjusted_prices,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "latest": values[-1],
        "values": values,
    }
