"""Long-only, single-stock backtest shared by all strategies.

A signal seen on a completed bar is filled at the next session's open. Stops are known before the
bar they act on; a gap through the stop fills at the open. Costs and slippage apply to both sides.
"""

from __future__ import annotations

import math
from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.strategies.common.base import Row

TRADING_DAYS = 252


class BacktestCosts(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    initial_capital: float = Field(default=1_000_000.0, ge=1_000, le=100_000_000)
    cost_bps_per_side: float = Field(default=15.0, ge=0, le=200)
    slippage_bps_per_side: float = Field(default=5.0, ge=0, le=200)


def run_backtest(rows: list[Row], start: date, costs: BacktestCosts) -> dict[str, Any]:
    """`rows` must include the bar before `start`, so the first session can act on its signal."""
    fee = costs.cost_bps_per_side / 10_000.0
    slip = costs.slippage_bps_per_side / 10_000.0
    cash = costs.initial_capital
    shares = 0
    entry_price = entry_fee = 0.0
    entry_date: date | None = None
    stop: float | None = None
    trades: list[dict[str, Any]] = []
    curve: list[tuple[date, float]] = []

    def sell(price: float, day: date, reason: str) -> None:
        nonlocal cash, shares, stop
        fill = price * (1.0 - slip)
        exit_fee = fill * shares * fee
        cash += fill * shares - exit_fee
        invested = entry_price * shares + entry_fee
        net = fill * shares - exit_fee - invested
        trades.append(
            {
                "entry_date": entry_date, "exit_date": day, "entry_price": entry_price, "exit_price": fill,
                "quantity": shares, "net_pnl": net, "return_pct": net / invested * 100.0, "exit_reason": reason,
            }
        )
        shares, stop = 0, None

    previous: Row | None = None
    for row in rows:
        if row["date"] < start:
            previous = row
            continue
        sold = False
        if shares and previous is not None:
            if previous["exit"]:
                sell(row["open"], row["date"], previous["label"])
                sold = True
            elif stop is not None and row["open"] <= stop:
                sell(row["open"], row["date"], "Gap below stop")
                sold = True
            elif stop is not None and row["low"] <= stop:
                sell(stop, row["date"], "Stop hit")
                sold = True
        if not shares and not sold and previous is not None and previous["enter"]:
            fill = row["open"] * (1.0 + slip)
            quantity = int(cash // (fill * (1.0 + fee)))
            if quantity > 0:
                shares, entry_price, entry_date = quantity, fill, row["date"]
                entry_fee = fill * quantity * fee
                cash -= fill * quantity + entry_fee
                stop = previous.get("stop_loss")
                if stop is not None and row["low"] <= stop:
                    sell(min(stop, row["open"]), row["date"], "Stop hit")
        if shares and stop is not None and row.get("trailing_stop") is not None:
            stop = max(stop, row["trailing_stop"])  # takes effect from the next session
        curve.append((row["date"], cash + shares * row["close"]))
        previous = row

    if shares and previous is not None:
        sell(previous["close"], previous["date"], "End of test window")
        curve[-1] = (curve[-1][0], cash)
    return {
        "summary": performance(costs.initial_capital, curve, trades),
        "trades": trades,
        "equity_curve": [{"date": day, "equity": value} for day, value in curve],
        "assumptions": {
            **costs.model_dump(),
            "execution": "Signals use the completed daily close and fill at the next session's open.",
            "side": "Long only, one stock, fully invested while a position is open.",
        },
    }


def performance(initial: float, curve: list[tuple[date, float]], trades: list[dict[str, Any]]) -> dict[str, Any]:
    values = [initial, *(value for _, value in curve)]
    final = values[-1]
    peak, drawdown = initial, 0.0
    for value in values:
        peak = max(peak, value)
        drawdown = min(drawdown, value / peak - 1.0)
    daily = [b / a - 1.0 for a, b in zip(values, values[1:])]
    sharpe = None
    if len(daily) > 1:
        mean = sum(daily) / len(daily)
        deviation = math.sqrt(sum((x - mean) ** 2 for x in daily) / (len(daily) - 1))
        if deviation > 1e-12:
            sharpe = mean / deviation * math.sqrt(TRADING_DAYS)
    span_days = (curve[-1][0] - curve[0][0]).days if curve else 0
    # Annualising a few weeks of returns gives meaningless numbers.
    cagr = ((final / initial) ** (365.25 / span_days) - 1.0) * 100.0 if span_days >= 90 and final > 0 else None
    wins = [t["net_pnl"] for t in trades if t["net_pnl"] > 0]
    losses = [t["net_pnl"] for t in trades if t["net_pnl"] < 0]
    return {
        "initial_capital": initial,
        "final_equity": final,
        "net_pnl": final - initial,
        "total_return_pct": (final / initial - 1.0) * 100.0,
        "cagr_pct": cagr,
        "max_drawdown_pct": drawdown * 100.0,
        "sharpe_ratio": sharpe,
        "win_rate_pct": len(wins) / len(trades) * 100.0 if trades else None,
        "trade_count": len(trades),
        "average_profit_per_trade": sum(t["net_pnl"] for t in trades) / len(trades) if trades else None,
        "profit_factor": sum(wins) / abs(sum(losses)) if losses else None,
    }
