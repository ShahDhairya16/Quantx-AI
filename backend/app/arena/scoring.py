"""Arena metrics, the published score, and plain facts about why a contestant did well."""

from __future__ import annotations

import math
from typing import Any

from app.arena.portfolio import Simulation
from app.strategies.common.backtest import TRADING_DAYS, performance

# Fixed scales: a contestant's score never depends on who else is competing.
RETURN_POINTS, SHARPE_POINTS, DRAWDOWN_POINTS = 40.0, 30.0, 30.0
SCORING_RULE = [
    {"name": "Return vs market", "points": RETURN_POINTS, "key": "return",
     "rule": "0 points at 20% behind the market, 20 when level, 40 at 20% ahead"},
    {"name": "Risk-adjusted return", "points": SHARPE_POINTS, "key": "sharpe",
     "rule": "Sharpe ratio: 0 points at -1 or below, 10 at 0, 30 at 2 or above"},
    {"name": "Loss control", "points": DRAWDOWN_POINTS, "key": "drawdown",
     "rule": "Worst fall from a peak: 30 points at 0%, none at 30% or more"},
]


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def score(total_return: float, market_return: float, sharpe: float | None, drawdown: float) -> dict[str, float]:
    parts = {
        "return": RETURN_POINTS * _clamp(0.5 + (total_return - market_return) / 40.0),
        "sharpe": SHARPE_POINTS * _clamp(((sharpe or 0.0) + 1.0) / 3.0),
        "drawdown": DRAWDOWN_POINTS * _clamp(1.0 - abs(drawdown) / 30.0),
    }
    return parts | {"total": sum(parts.values())}


def metrics(sim: Simulation, capital: float) -> dict[str, Any]:
    result = performance(capital, list(zip(sim.dates[1:], sim.equity[1:])), sim.trades)
    daily = [b / a - 1.0 for a, b in zip(sim.equity, sim.equity[1:])]
    volatility = None
    if len(daily) > 1:
        mean = sum(daily) / len(daily)
        volatility = math.sqrt(sum((x - mean) ** 2 for x in daily) / (len(daily) - 1) * TRADING_DAYS) * 100.0
    return result | {
        "volatility_pct": volatility,
        "average_exposure_pct": sum(sim.exposure[1:]) / max(1, len(sim.exposure) - 1) * 100.0,
        "turnover": sim.traded_value / (sum(sim.equity) / len(sim.equity)),
        "fees": sim.fees,
        "open_positions": len(sim.positions),
    }


def week_profile(sim: Simulation, market: Simulation) -> dict[str, dict[str, Any]]:
    """Average weekly return while the market rose and while it fell."""
    def weekly(source: Simulation) -> list[float]:
        ends = [i for i in range(1, len(source.dates))
                if i == len(source.dates) - 1 or source.dates[i].isocalendar()[:2] != source.dates[i + 1].isocalendar()[:2]]
        points = [0, *ends]
        return [(source.equity[b] / source.equity[a] - 1.0) * 100.0 for a, b in zip(points, points[1:])]

    pairs = list(zip(weekly(sim), weekly(market)))
    groups = {"rising": [own for own, all_ in pairs if all_ > 0], "falling": [own for own, all_ in pairs if all_ <= 0]}
    return {name: {"weeks": len(values), "average_pct": sum(values) / len(values) if values else None}
            for name, values in groups.items()}


def explain(winner: dict[str, Any], runner_up: dict[str, Any] | None, market_return: float) -> list[str]:
    """Statements built only from calculated numbers."""
    m, facts = winner["metrics"], []
    gap = m["total_return_pct"] - market_return
    place = "level with" if abs(gap) < 0.05 else f"{abs(gap):.1f} points {'ahead of' if gap > 0 else 'behind'}"
    facts.append(f"It returned {m['total_return_pct']:+.1f}%, {place} the market's {market_return:+.1f}%.")
    if runner_up:
        names = {"return": "return vs market", "sharpe": "risk-adjusted return", "drawdown": "loss control"}
        edges = {k: winner["score"][k] - runner_up["score"][k] for k in names}
        best = max(edges, key=edges.get)
        facts.append(f"Its biggest edge over {runner_up['name']} was {names[best]}, worth {edges[best]:.1f} extra points.")
    if m["trade_count"]:
        pnl = sorted((t["net_pnl"] for t in winner["trades"]), reverse=True)
        profit = sum(x for x in pnl if x > 0)
        held = f", and still held {m['open_positions']} stocks at the end" if m["open_positions"] else ""
        facts.append(f"It closed {m['trade_count']} trades, {m['win_rate_pct']:.0f}% of them at a profit{held}.")
        if profit > 0 and len(pnl) >= 6:
            share = sum(x for x in pnl[:3] if x > 0) / profit
            facts.append(f"Its three best closed trades made {share * 100:.0f}% of the profit from winning trades"
                         + (", so the result leans on a few winners." if share > 0.5 else "."))
    weeks = winner["weeks"]
    if weeks["rising"]["weeks"] and weeks["falling"]["weeks"]:
        facts.append(f"It averaged {weeks['rising']['average_pct']:+.2f}% in weeks the market rose and "
                     f"{weeks['falling']['average_pct']:+.2f}% in weeks it fell.")
    luck = winner["luck"]
    facts.append(f"Started on five different days in a row, it won {luck['wins']} of {luck['starts']} battles, "
                 f"returning between {luck['low_pct']:+.1f}% and {luck['high_pct']:+.1f}%.")
    return facts
