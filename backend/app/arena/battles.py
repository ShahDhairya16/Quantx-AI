"""Strategy battles: every strategy trades the same stocks, days, money and costs."""

from __future__ import annotations

import asyncio
import logging
from datetime import date, timedelta
from typing import Any

from app.arena import repository
from app.arena.portfolio import BuyAndHold, Settings, StrategyPolicy, market_calendar, open_positions, simulate
from app.arena.scoring import SCORING_RULE, explain, metrics, score, week_profile
from app.db import DatabaseError
from app.market_data import Bar, MarketDataError
from app.strategies.common.price_service import load_bars, upsert_instruments
from app.strategies.common.runner import StrategyRunner
from app.strategies.common.validation import InsufficientDataError, check_usable, clean_bars
from app.strategies.registry import STRATEGIES

logger = logging.getLogger(__name__)
# Two years of history before the first day lets every default indicator settle.
WARMUP_DAYS = 730
MIN_SESSIONS = 20
BENCHMARK = "market"
# A battle is repeated from this many consecutive start days to show how much was luck.
LUCK_STARTS = 5
RULE_TEXT = "40 return vs equal-weight market + 30 Sharpe + 30 drawdown; fixed scales"


def eligible_stocks(
    series: dict[str, list[Bar]], keys: list[str], start: date, end: date
) -> tuple[dict[str, list[Bar]], list[dict[str, str]]]:
    """The same stocks for everyone: one that any contestant could not trust is left out for all."""
    influence = max(STRATEGIES[k].influence_bars(STRATEGIES[k].params_model()) for k in keys)
    usable, excluded = {}, []
    for symbol, raw in sorted(series.items()):
        bars = clean_bars(raw, end).bars
        try:
            tested = sum(1 for bar in bars if bar.date >= start)
            if tested < 2:
                raise InsufficientDataError("No prices in this period")
            check_usable(bars, 2, influence=tested + influence)
            usable[symbol] = bars
        except InsufficientDataError as exc:
            excluded.append({"symbol": symbol, "error": str(exc)})
    return usable, excluded


def strategy_signals(key: str, stocks: dict[str, list[Bar]], first_day: date) -> dict[date, dict[str, dict[str, Any]]]:
    """Daily signals per stock from the strategy's own code and default parameters."""
    strategy = STRATEGIES[key]
    params = strategy.params_model()
    needed = strategy.minimum_bars(params)
    signals: dict[date, dict[str, dict[str, Any]]] = {}
    for symbol, bars in stocks.items():
        tail = sum(1 for bar in bars if bar.date >= first_day)
        offset = len(bars) - tail
        for i, row in enumerate(strategy.build_rows(bars, params, tail=tail)):
            if offset + i + 1 < needed:
                continue
            signals.setdefault(row["date"], {})[symbol] = {
                "enter": row["enter"], "exit": row["exit"], "label": row["label"], "score": strategy.score(row, params),
                "stop_loss": row.get("stop_loss"), "trailing_stop": row.get("trailing_stop"),
            }
    return signals


def run_battle(series: dict[str, list[Bar]], parameters: dict[str, Any], progress=lambda stage, done: None) -> dict[str, Any]:
    """Pure calculation: the same prices and parameters always give the same battle."""
    keys, start, end = parameters["contestants"], parameters["start_date"], parameters["end_date"]
    stocks, excluded = eligible_stocks(series, keys, start, end)
    if len(stocks) < 5:
        raise InsufficientDataError("Fewer than five stocks have usable prices for this period")
    by_day = {symbol: {bar.date: bar for bar in bars} for symbol, bars in stocks.items()}
    calendar = market_calendar(by_day, start, end)
    if len(calendar) <= MIN_SESSIONS:
        raise InsufficientDataError(f"This period has too few trading days; choose at least {MIN_SESSIONS}")
    costs = {k: parameters[k] for k in ("capital", "cost_bps_per_side", "slippage_bps_per_side")}
    market = simulate(calendar, by_day, BuyAndHold(list(stocks)), Settings(**costs, fractional=True))
    market_metrics = metrics(market, parameters["capital"])
    market_return = market_metrics["total_return_pct"]

    contestants, signals = [], {}
    for done, key in enumerate(keys, start=1):
        progress(f"{STRATEGIES[key].name} is trading", done - 1)
        signals[key] = strategy_signals(key, stocks, calendar[0])
        sim = simulate(calendar, by_day, StrategyPolicy(signals[key], parameters["max_positions"]), Settings(**costs))
        measured = metrics(sim, parameters["capital"])
        traded = bool(sim.trades or sim.positions)
        contestants.append({
            "key": key, "name": STRATEGIES[key].name, "is_benchmark": False, "metrics": measured, "rank": None,
            # Sitting in cash is not a result, so it earns no score.
            "score": score(measured["total_return_pct"], market_return, measured["sharpe_ratio"],
                           measured["max_drawdown_pct"]) if traded else None,
            "weeks": week_profile(sim, market), "open_positions": open_positions(sim), "warnings": sim.warnings,
            "equity": [round(v, 2) for v in sim.equity], "trades": sim.trades,
        })
    contestants.sort(key=lambda c: (c["score"] is None, -(c["score"] or {"total": 0})["total"],
                                    -c["metrics"]["total_return_pct"], c["key"]))
    ranked = [c for c in contestants if c["score"]]
    for position, item in enumerate(ranked, start=1):
        item["rank"] = position
    checks = luck_check(signals, by_day, calendar, parameters["max_positions"], costs)
    for item in contestants:
        item["luck"] = checks[item["key"]]
    contestants.append({
        "key": BENCHMARK, "name": "Equal-weight market", "is_benchmark": True, "metrics": market_metrics, "rank": None,
        "score": None, "weeks": week_profile(market, market), "open_positions": [], "warnings": [],
        "equity": [round(v, 2) for v in market.equity], "trades": [], "luck": None,
    })
    return {
        "summary": {
            "dates": calendar, "stocks": len(stocks), "excluded": excluded, "scoring_rule": SCORING_RULE,
            "why": explain(ranked[0], ranked[1] if len(ranked) > 1 else None, market_return) if ranked else [],
        },
        "contestants": contestants,
    }


def luck_check(signals: dict[str, Any], by_day: dict[str, dict[date, Bar]], calendar: list[date], max_positions: int,
               costs: dict[str, float]) -> dict[str, dict[str, Any]]:
    """The same battle begun on each of the first few days: wins and range of returns per contestant."""
    returns: dict[str, list[float]] = {key: [] for key in signals}
    wins = dict.fromkeys(signals, 0)
    for shift in range(LUCK_STARTS):
        days = calendar[shift:]
        market = simulate(days, by_day, BuyAndHold(list(by_day)), Settings(**costs, fractional=True))
        market_return = metrics(market, costs["capital"])["total_return_pct"]
        standings = []
        for key, values in signals.items():
            sim = simulate(days, by_day, StrategyPolicy(values, max_positions), Settings(**costs))
            m = metrics(sim, costs["capital"])
            returns[key].append(m["total_return_pct"])
            if sim.trades or sim.positions:
                points = score(m["total_return_pct"], market_return, m["sharpe_ratio"], m["max_drawdown_pct"])["total"]
                standings.append((-points, -m["total_return_pct"], key))
        if standings:
            wins[min(standings)[2]] += 1
    return {key: {"starts": LUCK_STARTS, "wins": wins[key], "low_pct": min(values), "high_pct": max(values)}
            for key, values in returns.items()}


class BattleRunner:
    def __init__(self, strategies: StrategyRunner) -> None:
        self.strategies = strategies
        self._tasks: set[asyncio.Task] = set()
        self._start_lock = asyncio.Lock()
        self._work_lock = asyncio.Lock()  # a battle is CPU-heavy, so they queue

    async def start(self, user: int, parameters: dict[str, Any]) -> tuple[str, bool]:
        """Returns (battle id, reused)."""
        adjusted = self.strategies.prices.adjusted
        async with self._start_lock:
            known = await asyncio.to_thread(repository.find_battle, user, params=parameters, adjusted=adjusted,
                                            statuses=("RUNNING", "COMPLETED"))
            if known:
                return known["run_uid"], True
            uid = await asyncio.to_thread(repository.create_battle, user, parameters, RULE_TEXT, adjusted, 1)
        task = asyncio.create_task(self._run(uid, parameters))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return uid, False

    async def _run(self, uid: str, parameters: dict[str, Any]) -> None:
        try:
            async with self._work_lock:
                universe = await self.strategies.universes.get(parameters["universe"])
                ids = await asyncio.to_thread(upsert_instruments, universe.members)
                total = len(ids) + len(parameters["contestants"])
                start = parameters["start_date"] - timedelta(days=WARMUP_DAYS)
                counts: asyncio.Queue[int | None] = asyncio.Queue()

                async def report() -> None:
                    while (count := await counts.get()) is not None:
                        await asyncio.to_thread(repository.battle_progress, uid, "Loading prices", count, total)

                reporter = asyncio.create_task(report())
                try:
                    errors = await self.strategies.prices.sync(ids, start, counts.put_nowait, until=parameters["end_date"])
                finally:
                    counts.put_nowait(None)
                    await reporter

                def work() -> None:
                    loaded = load_bars(list(ids.values()), start, parameters["end_date"])
                    series = {symbol: loaded[i] for symbol, i in ids.items() if loaded[i]}
                    result = run_battle(series, parameters, lambda stage, done: repository.battle_progress(
                        uid, stage, len(ids) + done, total))
                    summary = result["summary"]
                    seen = {item["symbol"] for item in summary["excluded"]}
                    summary["excluded"] += [{"symbol": s, "error": e} for s, e in errors.items() if s not in series and s not in seen]
                    summary["universe_source"] = universe.source
                    repository.complete_battle(uid, summary, result["contestants"], (summary["dates"][1], summary["dates"][-1]))

                await asyncio.to_thread(work)
        except (MarketDataError, DatabaseError, InsufficientDataError) as exc:
            await self._fail(uid, str(exc))
        except Exception:
            logger.exception("Arena battle %s failed", uid)
            await self._fail(uid, "Unexpected error while running the battle. See the server log.")

    @staticmethod
    async def _fail(uid: str, message: str) -> None:
        try:
            await asyncio.to_thread(repository.fail_battle, uid, message)
        except DatabaseError:
            logger.error("Could not record the failure of battle %s: %s", uid, message)

    async def close(self) -> None:
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
