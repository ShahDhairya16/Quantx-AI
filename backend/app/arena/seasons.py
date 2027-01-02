"""AI seasons: models decide on real closes going forward; the shared simulator keeps the score."""

from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx

from app.arena import repository
from app.arena.decisions import SYSTEM_PROMPT, check_orders, decision_deadline, market_table, parse_answer, user_prompt
from app.arena.llm import PROVIDERS, ProviderError, ask
from app.arena.portfolio import (
    BuyAndHold, DecisionPolicy, Order, Settings, Simulation, market_calendar, open_positions, simulate,
)
from app.arena.scoring import metrics, score
from app.db import DatabaseError, transaction
from app.market_data import Bar, MarketDataError
from app.strategies.common.calendar import IST, nse_holidays
from app.strategies.common.price_service import HISTORY_DAYS, load_bars, upsert_instruments
from app.strategies.common.repository import utc_now
from app.strategies.common.runner import StrategyRunner, market_date_of
from app.strategies.common.universe import saved_universe

logger = logging.getLogger(__name__)
MAX_ATTEMPTS_PER_DAY = 3
# A score after a handful of days would be noise.
MIN_SESSIONS_FOR_SCORE = 20


def now_ist() -> datetime:
    return datetime.now(timezone.utc).astimezone(IST)


def replay(agent: dict[str, Any], by_day: dict[str, dict[date, Bar]], calendar: list[date], capital: float) -> Simulation:
    decisions = {
        d["market_date"]: [
            Order(o["symbol"], o["action"], (o["weight_pct"] or 0.0) / 100.0, o["reason"]) for o in d["orders"]
        ]
        for d in agent["decisions"] if d["status"] == "OK"
    }
    return simulate(calendar, by_day, DecisionPolicy(decisions), Settings(capital=capital))


def season_calendar(by_day: dict[str, dict[date, Bar]], start: date, end: date) -> list[date]:
    """Starts on the first decision day itself, on which nothing can fill yet."""
    return [day for day in market_calendar(by_day, start, end) if day >= start]


def season_view(season: dict[str, Any], agents: list[dict[str, Any]], series: dict[str, list[Bar]]) -> dict[str, Any]:
    """Results recalculated from stored decisions and prices."""
    capital = float(season["starting_capital"])
    start, end = season["start_date"], season["last_market_date"]
    contestants: list[dict[str, Any]] = []
    dates: list[date] = []
    if start and end and series:
        by_day = {symbol: {bar.date: bar for bar in bars} for symbol, bars in series.items()}
        dates = season_calendar(by_day, start, end)
    if dates:
        first = [s for s in by_day if dates[0] in by_day[s]]
        market = simulate(dates, {s: by_day[s] for s in first}, BuyAndHold(first), Settings(capital=capital, fractional=True))
        market_metrics = metrics(market, capital)
        for agent in agents:
            sim = replay(agent, by_day, dates, capital)
            measured = metrics(sim, capital)
            scored = len(dates) > MIN_SESSIONS_FOR_SCORE and bool(sim.trades or sim.positions)
            contestants.append({
                "key": agent["provider"], "metrics": measured, "equity": [round(v, 2) for v in sim.equity],
                "trades": sim.trades, "open_positions": open_positions(sim), "warnings": sim.warnings,
                "cash_pct": sim.cash / sim.equity[-1] * 100.0,
                "score": score(measured["total_return_pct"], market_metrics["total_return_pct"], measured["sharpe_ratio"],
                               measured["max_drawdown_pct"]) if scored else None,
            })
        contestants.sort(key=lambda c: (-(c["score"] or {"total": 0})["total"], -c["metrics"]["total_return_pct"], c["key"]))
        contestants.append({"key": "market", "metrics": market_metrics, "equity": [round(v, 2) for v in market.equity],
                            "trades": [], "open_positions": [], "warnings": market.warnings, "cash_pct": 0.0, "score": None})
    return {"dates": dates, "contestants": contestants, "sessions_for_score": MIN_SESSIONS_FOR_SCORE}


class SeasonRunner:
    def __init__(self, strategies: StrategyRunner) -> None:
        self.strategies = strategies
        self._tasks: set[asyncio.Task] = set()

    async def start_round(self, season: dict[str, Any]) -> bool:
        """Begin today's decisions in the background. False when a round is already running."""
        if not await asyncio.to_thread(repository.claim_decision_run, season["id"]):
            return False
        task = asyncio.create_task(self.decide(season))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return True

    async def decide(self, season: dict[str, Any]) -> str:
        """One round for a season already claimed by this caller. Returns the closing message."""
        status, message = "FAILED", "Unexpected error. See the server log."
        try:
            message = await self._round(season)
            status = "IDLE"
        except (MarketDataError, DatabaseError) as exc:
            message = str(exc)
        except Exception:
            logger.exception("AI season %s round failed", season["id"])
        try:
            await asyncio.to_thread(repository.update_season, season["id"], run_status=status, run_message=message[:500])
        except DatabaseError:
            logger.error("Could not record the result of AI season %s: %s", season["id"], message)
        return message

    async def _round(self, season: dict[str, Any]) -> str:
        universe = await self.strategies.universes.get(season["universe"])
        ids = await asyncio.to_thread(upsert_instruments, universe.members)
        agents = await asyncio.to_thread(repository.agents_with_decisions, season["id"])
        # A stock can leave the index while a model still holds it, so its prices stay in scope.
        extra = {o["symbol"] for a in agents for d in a["decisions"] for o in d["orders"]} - set(ids)
        if extra:
            ids |= await asyncio.to_thread(upsert_instruments, [{"symbol": s, "company": s} for s in sorted(extra)])
        today = now_ist().date()
        start = today - timedelta(days=HISTORY_DAYS)
        await self.strategies.prices.sync(ids, start)
        loaded = await asyncio.to_thread(load_bars, list(ids.values()), start, today)
        series = {symbol: loaded[i] for symbol, i in ids.items() if loaded[i]}
        market_date = market_date_of(series)
        if market_date is None:
            raise MarketDataError("No prices are available yet.")
        await asyncio.to_thread(repository.update_season, season["id"], last_market_date=market_date)

        holidays = await asyncio.to_thread(nse_holidays)
        deadline = decision_deadline(market_date, holidays)
        if now_ist() >= deadline:
            return (f"Results are updated to {market_date:%d %b %Y}. Decisions on that close had to be made before "
                    f"{deadline:%d %b, %H:%M} IST. Come back after today's closing prices are published, usually by 7 pm.")
        waiting = [
            a for a in agents
            if not any(d["market_date"] == market_date and (d["status"] == "OK" or d["attempts"] >= MAX_ATTEMPTS_PER_DAY)
                       for d in a["decisions"])
        ]
        if not waiting:
            return f"Every model has already had its turn for {market_date:%d %b %Y}."
        if season["start_date"] is None:
            await asyncio.to_thread(repository.update_season, season["id"], start_date=market_date)
            season = season | {"start_date": market_date}
        await asyncio.to_thread(repository.update_season, season["id"], run_message="The models are deciding")

        table = await asyncio.to_thread(
            market_table, {s: bars for s, bars in series.items() if s not in extra}, market_date)
        if not table:
            raise MarketDataError("No stock has enough usable prices for a decision.")
        by_day = {symbol: {bar.date: bar for bar in bars} for symbol, bars in series.items()}
        calendar = season_calendar(by_day, season["start_date"], market_date)
        capital = float(season["starting_capital"])
        async with httpx.AsyncClient() as client:
            results = await asyncio.gather(*(
                self._ask_agent(agent, replay(agent, by_day, calendar, capital), table, market_date, deadline, capital, client)
                for agent in waiting
            ))
        return f"{sum(results)} of {len(waiting)} models decided on the close of {market_date:%d %b %Y}."

    @staticmethod
    async def _ask_agent(agent, sim: Simulation, table, market_date: date, deadline: datetime, capital: float, client) -> bool:
        provider = PROVIDERS[agent["provider"]]
        fields: dict[str, Any]
        try:
            answer = await ask(provider, agent["model"], SYSTEM_PROMPT, user_prompt(market_date, table, sim, capital), client)
            fields = {"usage": answer.usage, "latency_ms": answer.latency_ms}
            if now_ist() >= deadline:
                raise ProviderError(f"{provider.name} answered after the market opened, so the decision does not count.")
            try:
                parsed = parse_answer(answer.text)
            except ValueError as exc:
                await asyncio.to_thread(repository.save_decision, agent["id"], market_date, status="FAILED",
                                        error=f"{exc}.", decided_at=utc_now(), **fields)
                return False
            accepted, rejected = check_orders(parsed["orders"], set(table), sim)
            await asyncio.to_thread(
                repository.save_decision, agent["id"], market_date, status="OK", outlook=str(parsed.get("outlook") or ""),
                orders=accepted, rejected=rejected, decided_at=utc_now(), **fields)
            return True
        except ProviderError as exc:
            await asyncio.to_thread(repository.save_decision, agent["id"], market_date, status="FAILED", error=str(exc))
            return False

    async def view(self, season: dict[str, Any], agents: list[dict[str, Any]]) -> dict[str, Any]:
        """Uses stored prices only, so opening the page never waits for a download."""
        def work() -> dict[str, Any]:
            if not season["start_date"]:
                return season_view(season, agents, {})
            universe = saved_universe(season["universe"])
            members = {m["symbol"]: m for m in (universe.members if universe else [])}
            for agent in agents:
                for decision in agent["decisions"]:
                    for order in decision["orders"]:
                        members.setdefault(order["symbol"], {"symbol": order["symbol"], "company": order["symbol"]})
            if not members:
                return season_view(season, agents, {})
            ids = instrument_ids(list(members))
            loaded = load_bars(list(ids.values()), season["start_date"], season["last_market_date"] or season["start_date"])
            return season_view(season, agents, {symbol: loaded[i] for symbol, i in ids.items() if loaded[i]})

        return await asyncio.to_thread(work)

    async def close(self) -> None:
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)


def instrument_ids(symbols: list[str]) -> dict[str, int]:
    with transaction() as cursor:
        marks = ", ".join(["%s"] * len(symbols))
        cursor.execute(f"SELECT id, symbol FROM instruments WHERE exchange_code = 'NSE' AND symbol IN ({marks})", symbols)
        return {row["symbol"]: row["id"] for row in cursor.fetchall()}
