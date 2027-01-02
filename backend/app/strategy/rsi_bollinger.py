from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from typing import Any

from app.market_data import Bar


@dataclass(frozen=True)
class StrategyParameters:
    rsi_period: int = 14
    rsi_oversold: float = 30.0
    rsi_exit: float = 50.0
    bb_period: int = 20
    bb_std: float = 2.0
    stop_loss_pct: float = 5.0
    cost_bps_per_side: float = 15.0
    slippage_bps_per_side: float = 5.0


def calculate_indicators(bars: list[Bar], params: StrategyParameters) -> list[dict[str, Any]]:
    closes = [bar.close for bar in bars]
    rsi: list[float | None] = [None] * len(bars)
    gains = [max(closes[i] - closes[i - 1], 0.0) for i in range(1, len(closes))]
    losses = [max(closes[i - 1] - closes[i], 0.0) for i in range(1, len(closes))]
    p = params.rsi_period
    if len(closes) > p:
        avg_gain = sum(gains[:p]) / p
        avg_loss = sum(losses[:p]) / p
        rsi[p] = 100.0 if avg_loss == 0 else 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)
        for i in range(p + 1, len(closes)):
            avg_gain = (avg_gain * (p - 1) + gains[i - 1]) / p
            avg_loss = (avg_loss * (p - 1) + losses[i - 1]) / p
            rsi[i] = 100.0 if avg_loss == 0 else 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)

    result: list[dict[str, Any]] = []
    for i, bar in enumerate(bars):
        middle = lower = upper = None
        if i + 1 >= params.bb_period:
            window = closes[i + 1 - params.bb_period : i + 1]
            middle = sum(window) / params.bb_period
            variance = sum((value - middle) ** 2 for value in window) / params.bb_period
            deviation = math.sqrt(variance)
            lower = middle - params.bb_std * deviation
            upper = middle + params.bb_std * deviation
        result.append(
            {
                "bar": bar,
                "rsi": rsi[i],
                "middle": middle,
                "lower": lower,
                "upper": upper,
                "entry": False,
                "exit": False,
                "reason": "Waiting for indicator warm-up",
            }
        )

    armed = False
    for i in range(1, len(result)):
        current, previous = result[i], result[i - 1]
        if (
            current["rsi"] is None
            or previous["rsi"] is None
            or current["lower"] is None
            or previous["lower"] is None
        ):
            continue
        if previous["bar"].close <= previous["lower"] and previous["rsi"] <= params.rsi_oversold:
            armed = True
        entry = (
            armed
            and current["bar"].close > current["lower"]
            and current["rsi"] > previous["rsi"]
        )
        exit_signal = (
            current["bar"].close >= current["middle"]
            or current["rsi"] >= params.rsi_exit
        )
        current["entry"] = entry
        current["exit"] = exit_signal
        if entry:
            current["reason"] = (
                f"Close recovered above the lower Bollinger Band and RSI turned up "
                f"({current['rsi']:.1f}); setup was armed by an oversold band close."
            )
            armed = False
        elif exit_signal:
            current["reason"] = "Exit condition: close reached the middle band or RSI exit threshold."
        elif armed:
            current["reason"] = "Oversold lower-band setup is armed; waiting for recovery confirmation."
        else:
            current["reason"] = "No confirmed entry."
    return result


def scan_latest(bars: list[Bar], params: StrategyParameters, start_date: date, end_date: date) -> dict[str, Any] | None:
    if not bars:
        return None
    rows = calculate_indicators(bars, params)
    eligible = [row for row in rows if start_date <= row["bar"].date <= end_date]
    if not eligible:
        return None
    row = eligible[-1]
    signal = "BUY" if row["entry"] else "EXIT IF HELD" if row["exit"] else "WAIT"
    return {
        "date": row["bar"].date.isoformat(),
        "close": round(row["bar"].close, 2),
        "rsi": None if row["rsi"] is None else round(row["rsi"], 2),
        "bb_lower": None if row["lower"] is None else round(row["lower"], 2),
        "bb_middle": None if row["middle"] is None else round(row["middle"], 2),
        "bb_upper": None if row["upper"] is None else round(row["upper"], 2),
        "signal": signal,
        "reason": row["reason"],
        "adjusted_prices": row["bar"].adjusted,
    }


def backtest(bars: list[Bar], params: StrategyParameters, start_date: date, end_date: date, initial_capital: float) -> dict[str, Any]:
    rows = calculate_indicators(bars, params)
    rows = [row for row in rows if row["bar"].date <= end_date]
    cash = float(initial_capital)
    shares = 0
    entry_price = 0.0
    entry_fee = 0.0
    stop_price = 0.0
    entry_date: date | None = None
    trades: list[dict[str, Any]] = []
    equity: list[tuple[date, float]] = []
    fee_rate = params.cost_bps_per_side / 10_000.0
    slip_rate = params.slippage_bps_per_side / 10_000.0

    def close_position(fill: float, when: date, reason: str) -> None:
        nonlocal cash, shares, entry_price, entry_fee, stop_price, entry_date
        sell_price = fill * (1.0 - slip_rate)
        gross = (sell_price - entry_price) * shares
        exit_fee = sell_price * shares * fee_rate
        cash += sell_price * shares - exit_fee
        net = gross - entry_fee - exit_fee
        trades.append(
            {
                "entry_date": entry_date.isoformat() if entry_date else "",
                "exit_date": when.isoformat(),
                "entry_price": round(entry_price, 2),
                "exit_price": round(sell_price, 2),
                "quantity": shares,
                "net_pnl": round(net, 2),
                "return_pct": round(net / max(entry_price * shares + entry_fee, 1) * 100.0, 2),
                "exit_reason": reason,
            }
        )
        shares = 0
        entry_price = 0.0
        entry_fee = 0.0
        stop_price = 0.0
        entry_date = None

    for i, row in enumerate(rows):
        bar: Bar = row["bar"]
        previous = rows[i - 1] if i else None
        exited_this_bar = False
        if previous is not None and bar.date >= start_date and shares:
            if bar.open <= stop_price:
                close_position(bar.open, bar.date, "Gap below stop")
                exited_this_bar = True
            elif bar.low <= stop_price:
                close_position(stop_price, bar.date, "Stop loss")
                exited_this_bar = True
            elif previous["exit"]:
                close_position(bar.open, bar.date, "RSI/Bollinger exit")
                exited_this_bar = True

        if previous is not None and bar.date >= start_date and not shares and not exited_this_bar and previous["entry"]:
            buy_price = bar.open * (1.0 + slip_rate)
            quantity = int(cash // (buy_price * (1.0 + fee_rate)))
            if quantity > 0:
                entry_fee = buy_price * quantity * fee_rate
                cash -= buy_price * quantity + entry_fee
                shares = quantity
                entry_price = buy_price
                entry_date = bar.date
                stop_price = buy_price * (1.0 - params.stop_loss_pct / 100.0)

        market_value = shares * bar.close
        equity.append((bar.date, cash + market_value))

    if shares and rows:
        last = rows[-1]["bar"]
        close_position(last.close, last.date, "End of test window")
        if equity:
            equity[-1] = (last.date, cash)

    values = [value for day, value in equity if day >= start_date]
    peak = float(initial_capital)
    max_drawdown = 0.0
    for value in values:
        peak = max(peak, value)
        if peak:
            max_drawdown = min(max_drawdown, (value / peak - 1.0) * 100.0)
    wins = sum(1 for trade in trades if trade["net_pnl"] > 0)
    gross_profit = sum(trade["net_pnl"] for trade in trades if trade["net_pnl"] > 0)
    gross_loss = abs(sum(trade["net_pnl"] for trade in trades if trade["net_pnl"] < 0))
    final_equity = cash
    return {
        "summary": {
            "initial_capital": round(initial_capital, 2),
            "final_equity": round(final_equity, 2),
            "net_pnl": round(final_equity - initial_capital, 2),
            "total_return_pct": round((final_equity / initial_capital - 1.0) * 100.0, 2),
            "max_drawdown_pct": round(max_drawdown, 2),
            "trade_count": len(trades),
            "win_rate_pct": round(wins / len(trades) * 100.0, 2) if trades else 0.0,
            "profit_factor": round(gross_profit / gross_loss, 2) if gross_loss else None,
        },
        "trades": trades,
        "equity_curve": [
            {"date": day.isoformat(), "equity": round(value, 2)}
            for day, value in equity
            if day >= start_date
        ],
        "parameters": {
            "rsi_period": params.rsi_period,
            "rsi_oversold": params.rsi_oversold,
            "rsi_exit": params.rsi_exit,
            "bb_period": params.bb_period,
            "bb_std": params.bb_std,
            "stop_loss_pct": params.stop_loss_pct,
            "cost_bps_per_side": params.cost_bps_per_side,
            "slippage_bps_per_side": params.slippage_bps_per_side,
            "execution": "Signal uses completed daily close; order simulated at next session open.",
        },
    }
