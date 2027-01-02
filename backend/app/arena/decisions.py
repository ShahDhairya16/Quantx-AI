"""What an AI contestant sees, and how its answer becomes checked orders."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from typing import Any

from app.arena.portfolio import Simulation, open_positions
from app.market_data import Bar
from app.strategies.common.calendar import IST, is_session
from app.strategies.common.validation import InsufficientDataError, check_usable, clean_bars
from app.strategies.registry import STRATEGIES

MAX_POSITIONS = 10
MAX_WEIGHT_PCT = 20.0
MIN_WEIGHT_PCT = 1.0
MAX_ORDERS = 20

SYSTEM_PROMPT = f"""You manage one simulated portfolio of Indian shares in a paper-trading contest between AI models. \
No real money is involved. Every contestant gets the same data, starting money and rules.

Goal: the best score, made of return compared with the market, risk-adjusted return (Sharpe ratio) and a small worst loss.

Rules:
- You decide once per trading day after the close. Orders fill at the next session's open.
- Long only, no leverage. Hold at most {MAX_POSITIONS} stocks.
- BUY opens a new position of {MIN_WEIGHT_PCT:.0f} to {MAX_WEIGHT_PCT:.0f} percent of the account. You cannot add to a stock you hold.
- SELL closes the whole position.
- Every order costs 0.15% plus 0.05% slippage, so doing nothing is often right.
- Trade only symbols in the table. Use only the data given; do not claim news you were not given.

Answer with one JSON object and nothing else:
{{"outlook": "your view in one or two sentences", "orders": [{{"symbol": "ABC", "action": "BUY", "weight_pct": 10, \
"reason": "one sentence that cites the data"}}]}}
For SELL leave out weight_pct. For no trades use "orders": []."""


def decision_deadline(market_date: date, holidays: frozenset[date]) -> datetime:
    """09:15 IST on the next session: after that the fill price is already public."""
    day = market_date + timedelta(days=1)
    while not is_session(day, holidays):
        day += timedelta(days=1)
    return datetime(day.year, day.month, day.day, 9, 15, tzinfo=IST)


def _change(bars: list[Bar], sessions: int) -> float | None:
    return (bars[-1].close / bars[-1 - sessions].close - 1.0) * 100.0 if len(bars) > sessions else None


def market_table(series: dict[str, list[Bar]], market_date: date) -> dict[str, dict[str, float | None]]:
    """One row per tradable stock, using the platform's own indicator code."""
    table = {}
    for symbol, raw in sorted(series.items()):
        bars = clean_bars(raw, market_date).bars
        try:
            check_usable(bars, 60, market_date, influence=260)
        except InsufficientDataError:
            continue

        def latest(key: str, bars: list[Bar] = bars) -> dict[str, Any]:
            strategy = STRATEGIES[key]
            return strategy.build_rows(bars, strategy.params_model(), tail=1)[-1]

        momentum, bands, trend, macd, channel = (latest(k) for k in ("momentum", "bollinger", "ema", "macd", "donchian"))
        histogram = macd["histogram"]
        table[symbol] = {
            "close": bars[-1].close, "chg_1d%": _change(bars, 1), "chg_21d%": _change(bars, 21),
            "ret_6m%": momentum["return_short"], "ret_12m%": momentum["return_long"], "vol_1y%": momentum["volatility"],
            "rsi14": bands["rsi"], "bollinger_%b": bands["percent_b"], "ema20_vs_50%": trend["fast_slow_gap"],
            "price_vs_ema200%": trend["price_trend_gap"],
            "macd_hist%": None if histogram is None else histogram / bars[-1].close * 100.0,
            "20d_channel%": channel["channel_position"], "volume_x_avg": channel["volume_ratio"],
        }
    return table


def user_prompt(market_date: date, table: dict[str, dict[str, float | None]], sim: Simulation, capital: float) -> str:
    columns = list(next(iter(table.values())))
    lines = ["symbol," + ",".join(columns)]
    lines += [symbol + "," + ",".join("" if row[c] is None else f"{row[c]:.2f}" for c in columns) for symbol, row in table.items()]
    held = [
        {"symbol": p["symbol"], "weight_pct": round(p["weight_pct"], 1), "return_pct": round(p["return_pct"], 2),
         "entry_date": p["entry_date"].isoformat()}
        for p in open_positions(sim)
    ]
    account = {
        "date": market_date.isoformat(), "account_value": round(sim.equity[-1]), "started_with": round(capital),
        "cash_pct": round(sim.cash / sim.equity[-1] * 100.0, 1), "positions": held,
    }
    return f"Your account:\n{json.dumps(account)}\n\nDaily data after the close of {market_date} (prices in INR):\n" + "\n".join(lines)


def parse_answer(text: str) -> dict[str, Any]:
    """The JSON object in the answer, tolerating a code fence or stray words around it."""
    start, end = text.find("{"), text.rfind("}")
    try:
        answer = json.loads(text[start : end + 1])
    except ValueError as exc:
        raise ValueError("The answer was not valid JSON") from exc
    if not isinstance(answer, dict) or not isinstance(answer.get("orders"), list):
        raise ValueError("The answer had no list of orders")
    return answer


def check_orders(raw_orders: list[Any], tradable: set[str], sim: Simulation) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(accepted, rejected). Rules are enforced here, never trusted to the model."""
    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    total = sim.equity[-1]
    value = {symbol: p.quantity * p.last_price / total * 100.0 for symbol, p in sim.positions.items()}
    seen: set[str] = set()
    parsed = []
    for raw in raw_orders[:MAX_ORDERS]:
        item = raw if isinstance(raw, dict) else {}
        symbol, action = str(item.get("symbol", "")).strip().upper()[:30], str(item.get("action", "")).strip().upper()[:10]
        weight = item.get("weight_pct")
        weight = float(weight) if isinstance(weight, (int, float)) and not isinstance(weight, bool) else None
        parsed.append({"symbol": symbol, "action": action, "weight_pct": weight, "reason": str(item.get("reason", ""))[:300]})
    # Sells first, as the simulator fills them, so their cash and slots count for the buys.
    parsed.sort(key=lambda order: order["action"] != "SELL")
    cash, slots = sim.cash / total * 100.0, MAX_POSITIONS - len(sim.positions)
    for order in parsed:
        symbol, weight = order["symbol"], order["weight_pct"]
        problem = None
        if order["action"] not in {"BUY", "SELL"}:
            problem = "Unknown action"
        elif symbol in seen:
            problem = "Second order for the same stock"
        elif order["action"] == "SELL":
            if symbol not in sim.positions:
                problem = "Not held"
        elif symbol not in tradable:
            problem = "Not in today's list"
        elif symbol in sim.positions:
            problem = "Already held"
        elif weight is None or not MIN_WEIGHT_PCT <= weight <= MAX_WEIGHT_PCT:
            problem = f"Size must be {MIN_WEIGHT_PCT:.0f}-{MAX_WEIGHT_PCT:.0f}% of the account"
        elif slots <= 0:
            problem = f"Limit of {MAX_POSITIONS} stocks reached"
        elif weight > cash + 0.5:
            problem = "Not enough cash"
        seen.add(symbol)
        if problem:
            rejected.append(order | {"problem": problem})
            continue
        if order["action"] == "SELL":
            order["weight_pct"] = None
            cash, slots = cash + value[symbol], slots + 1
        else:
            cash, slots = cash - weight, slots - 1
        accepted.append(order)
    return accepted, rejected
