"""The one portfolio simulator used by strategies, AI models and the benchmark alike.

A decision made on a completed day fills at the next session's open. Sells go first so their cash
can fund buys. Costs and slippage apply to both sides. Long only, no leverage.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal, Protocol

from app.market_data import Bar
from app.strategies.common.validation import CORPORATE_ACTION_DROP, CORPORATE_ACTION_RISE


@dataclass(frozen=True)
class Order:
    symbol: str
    side: Literal["BUY", "SELL"]
    weight: float = 0.0  # share of account value to buy; a sell always closes the position
    reason: str = ""


@dataclass
class Position:
    quantity: float
    entry_price: float
    entry_fee: float
    entry_date: date
    reason: str
    last_price: float
    stop: float | None = None


@dataclass(frozen=True)
class Settings:
    capital: float = 1_000_000.0
    cost_bps_per_side: float = 15.0
    slippage_bps_per_side: float = 5.0
    fractional: bool = False


class Policy(Protocol):
    def orders(self, day: date, positions: dict[str, Position]) -> list[Order]: ...

    def stops(self, day: date, symbol: str) -> tuple[float | None, float | None]:
        """(initial stop, trailing stop) known after the close of `day`."""
        ...


@dataclass
class Simulation:
    dates: list[date]
    equity: list[float]
    exposure: list[float]
    cash: float
    positions: dict[str, Position]
    trades: list[dict[str, Any]]
    fees: float = 0.0
    traded_value: float = 0.0
    warnings: list[str] = field(default_factory=list)


def simulate(calendar: list[date], bars: dict[str, dict[date, Bar]], policy: Policy, settings: Settings) -> Simulation:
    """`calendar[0]` is the last day before trading starts: decisions are made on it, nothing fills."""
    fee = settings.cost_bps_per_side / 10_000.0
    slip = settings.slippage_bps_per_side / 10_000.0
    sim = Simulation([calendar[0]], [settings.capital], [0.0], settings.capital, {}, [])
    pending = policy.orders(calendar[0], {})
    signal_day = calendar[0]

    def sell(symbol: str, price: float, day: date, reason: str) -> None:
        position = sim.positions.pop(symbol)
        fill = price * (1.0 - slip)
        proceeds = fill * position.quantity
        exit_fee = proceeds * fee
        sim.cash += proceeds - exit_fee
        sim.fees += exit_fee
        sim.traded_value += proceeds
        invested = position.entry_price * position.quantity + position.entry_fee
        net = proceeds - exit_fee - invested
        sim.trades.append({
            "symbol": symbol, "entry_date": position.entry_date, "exit_date": day, "entry_price": position.entry_price,
            "exit_price": fill, "quantity": position.quantity, "net_pnl": net, "return_pct": net / invested * 100.0,
            "entry_reason": position.reason, "exit_reason": reason,
        })

    for day in calendar[1:]:
        today = {symbol: days[day] for symbol, days in bars.items() if day in days}
        unfilled: list[Order] = []
        for order in (o for o in pending if o.side == "SELL" and o.symbol in sim.positions):
            if order.symbol in today:
                sell(order.symbol, today[order.symbol].open, day, order.reason)
            else:
                unfilled.append(order)  # halted: try again at the next session
        for order in (o for o in pending if o.side == "BUY" and o.symbol in today and o.symbol not in sim.positions):
            fill = today[order.symbol].open * (1.0 + slip)
            budget = min(order.weight * sim.equity[-1], sim.cash)
            quantity = budget / (fill * (1.0 + fee))
            if not settings.fractional:
                quantity = int(quantity + 1e-9)
            if quantity <= 0:
                continue
            entry_fee = fill * quantity * fee
            sim.cash -= fill * quantity + entry_fee
            sim.fees += entry_fee
            sim.traded_value += fill * quantity
            initial_stop, _ = policy.stops(signal_day, order.symbol)
            sim.positions[order.symbol] = Position(quantity, fill, entry_fee, day, order.reason, fill, initial_stop)
        for symbol in list(sim.positions):
            position, bar = sim.positions[symbol], today.get(symbol)
            if bar is None:
                continue
            if position.stop is not None and bar.low <= position.stop:
                sell(symbol, min(position.stop, bar.open), day, "Stop hit")
                continue
            jump = bar.open / position.last_price - 1.0
            if not bar.adjusted and position.entry_date < day and not CORPORATE_ACTION_DROP <= jump <= CORPORATE_ACTION_RISE:
                sim.warnings.append(f"{symbol} moved {jump * 100:+.0f}% overnight on {day} while held: possible unadjusted split.")
            position.last_price = bar.close
            _, trailing = policy.stops(day, symbol)
            if position.stop is not None and trailing is not None:
                position.stop = max(position.stop, trailing)
        invested = sum(p.quantity * p.last_price for p in sim.positions.values())
        sim.dates.append(day)
        sim.equity.append(sim.cash + invested)
        sim.exposure.append(invested / sim.equity[-1])
        pending = unfilled + policy.orders(day, sim.positions)
        signal_day = day
    return sim


def open_positions(sim: Simulation) -> list[dict[str, Any]]:
    total = sim.equity[-1]
    return [
        {
            "symbol": symbol, "quantity": p.quantity, "entry_date": p.entry_date, "entry_price": p.entry_price,
            "price": p.last_price, "weight_pct": p.quantity * p.last_price / total * 100.0,
            "return_pct": (p.last_price / p.entry_price - 1.0) * 100.0, "entry_reason": p.reason,
        }
        for symbol, p in sorted(sim.positions.items(), key=lambda item: -item[1].quantity * item[1].last_price)
    ]


def market_calendar(bars: dict[str, dict[date, Bar]], start: date, end: date) -> list[date]:
    """Sessions in [start, end] on which most stocks traded, plus the session before them."""
    counts: dict[date, int] = {}
    for days in bars.values():
        for day in days:
            if day <= end:
                counts[day] = counts.get(day, 0) + 1
    sessions = sorted(day for day, count in counts.items() if count * 2 >= len(bars))
    inside = [day for day in sessions if day >= start]
    before = [day for day in sessions if day < start]
    return before[-1:] + inside


class BuyAndHold:
    """Equal weight in every stock from the first session: the market contestants must beat."""

    def __init__(self, symbols: list[str]) -> None:
        self.symbols = symbols
        self.placed = False

    def orders(self, day: date, positions: dict[str, Position]) -> list[Order]:
        if self.placed:
            return []
        self.placed = True
        return [Order(symbol, "BUY", 1.0 / len(self.symbols), "Equal-weight market") for symbol in self.symbols]

    def stops(self, day: date, symbol: str) -> tuple[None, None]:
        return None, None


class StrategyPolicy:
    """Trades a strategy's own entry and exit signals, filling free slots with its best-ranked stocks."""

    def __init__(self, signals: dict[date, dict[str, dict[str, Any]]], max_positions: int) -> None:
        self.signals = signals
        self.max_positions = max_positions

    def orders(self, day: date, positions: dict[str, Position]) -> list[Order]:
        today = self.signals.get(day, {})
        sells = [Order(s, "SELL", reason=today[s]["label"]) for s in sorted(positions) if s in today and today[s]["exit"]]
        free = self.max_positions - (len(positions) - len(sells))
        wanted = sorted(
            (s for s, row in today.items() if row["enter"] and row["score"] is not None and s not in positions),
            key=lambda s: (-today[s]["score"], s),
        )
        return sells + [Order(s, "BUY", 1.0 / self.max_positions, today[s]["label"]) for s in wanted[:free]]

    def stops(self, day: date, symbol: str) -> tuple[float | None, float | None]:
        row = self.signals.get(day, {}).get(symbol, {})
        return row.get("stop_loss"), row.get("trailing_stop")


class DecisionPolicy:
    """Replays stored decisions, such as those of an AI model."""

    def __init__(self, decisions: dict[date, list[Order]]) -> None:
        self.decisions = decisions

    def orders(self, day: date, positions: dict[str, Position]) -> list[Order]:
        return self.decisions.get(day, [])

    def stops(self, day: date, symbol: str) -> tuple[None, None]:
        return None, None
