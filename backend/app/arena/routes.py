"""Arena API: strategy battles and AI seasons."""

from __future__ import annotations

import asyncio
from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.arena import repository
from app.arena.battles import BattleRunner
from app.arena.llm import PROVIDERS
from app.arena.scoring import SCORING_RULE
from app.arena.seasons import SeasonRunner
from app.auth import get_current_user
from app.strategies.common.calendar import latest_expected_session, nse_holidays
from app.strategies.engine import jsonable, runner
from app.strategies.registry import STRATEGIES
from app.strategies.routes import UserId

router = APIRouter(prefix="/api/v1/arena", tags=["arena"], dependencies=[Depends(get_current_user)])
battles = BattleRunner(runner)
seasons = SeasonRunner(runner)
DISCLAIMER = (
    "Simulated paper trading for education. Stocks are today's index members, so past periods contain survivorship "
    "bias. Winning here does not show that a strategy or model makes money."
)
UniverseName = Literal["NIFTY50", "NIFTY200"]


class BattleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    universe: UniverseName = "NIFTY50"
    start_date: date
    end_date: date | None = Field(default=None, description="Defaults to the latest session.")
    capital: float = Field(default=1_000_000.0, ge=100_000, le=100_000_000)
    max_positions: int = Field(default=10, ge=1, le=20)
    cost_bps_per_side: float = Field(default=15.0, ge=0, le=200)
    slippage_bps_per_side: float = Field(default=5.0, ge=0, le=200)
    contestants: list[str] = Field(default_factory=lambda: list(STRATEGIES), min_length=2, max_length=len(STRATEGIES))

    @model_validator(mode="after")
    def check(self) -> BattleRequest:
        unknown = set(self.contestants) - set(STRATEGIES)
        if unknown or len(set(self.contestants)) != len(self.contestants):
            raise ValueError("contestants must be different strategies from: " + ", ".join(STRATEGIES))
        return self


class SeasonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    universe: UniverseName = "NIFTY50"
    capital: float = Field(default=1_000_000.0, ge=100_000, le=100_000_000)
    agents: list[str] = Field(min_length=1, max_length=len(PROVIDERS))

    @model_validator(mode="after")
    def check(self) -> SeasonRequest:
        if set(self.agents) - set(PROVIDERS):
            raise ValueError("agents must be from: " + ", ".join(PROVIDERS))
        return self


def require_user(user: UserId) -> int:
    if user is None:
        raise HTTPException(status_code=403, detail="This account no longer exists.")
    return user


ArenaUser = Annotated[int, Depends(require_user)]


def battle_header(run: dict[str, Any]) -> dict[str, Any]:
    return {
        "battle_id": run["run_uid"], "status": run["status"], "parameters": run["parameters"], "stage": run["stage"],
        "processed_steps": run["processed_steps"], "total_steps": run["total_steps"], "error": run["error_detail"],
        "start_date": run["start_date"], "end_date": run["end_date"], "adjusted_prices": bool(run["adjusted_prices"]),
        "created_at": run["created_at_utc"], "completed_at": run["completed_at_utc"],
    }


async def battle_payload(run: dict[str, Any]) -> dict[str, Any]:
    payload = battle_header(run)
    if run["status"] == "COMPLETED":
        payload |= run["summary"] | {"contestants": await asyncio.to_thread(repository.battle_results, run["id"])}
    return jsonable(payload | {"disclaimer": DISCLAIMER})


@router.get("", summary="Contestants, AI connections and the scoring rule")
async def arena_info(user: ArenaUser) -> dict[str, Any]:
    return {
        "strategies": [{"key": s.key, "name": s.name} for s in STRATEGIES.values()],
        "providers": [{"key": p.key, "name": p.name, "model": p.model, "connected": bool(p.api_key), "free_plan": p.free_plan,
                       "key_variable": p.key_variable} for p in PROVIDERS.values()],
        "scoring_rule": SCORING_RULE, "adjusted_prices": runner.prices.adjusted, "disclaimer": DISCLAIMER,
    }


@router.post("/battles", status_code=202, summary="Start a strategy battle",
             responses={200: {"description": "The same battle already exists."}})
async def start_battle(request: BattleRequest, response: Response, user: ArenaUser) -> dict[str, Any]:
    latest = latest_expected_session(holidays=await asyncio.to_thread(nse_holidays))
    end = min(request.end_date or latest, latest)
    if (end - request.start_date).days < 30:
        raise HTTPException(status_code=422, detail="Choose a period of at least 30 days that ends on or before the latest session.")
    if (end - request.start_date).days > 3 * 366:
        raise HTTPException(status_code=422, detail="A battle can cover at most three years.")
    parameters = request.model_dump() | {"end_date": end, "contestants": sorted(request.contestants, key=list(STRATEGIES).index)}
    uid, reused = await battles.start(user, parameters)
    run = await asyncio.to_thread(repository.find_battle, user, uid=uid)
    if run["status"] == "COMPLETED":
        response.status_code = 200
    return jsonable(battle_header(run) | {"reused": reused})


@router.get("/battles", summary="Your recent battles")
async def list_battles(user: ArenaUser, limit: Annotated[int, Query(ge=1, le=50)] = 10) -> dict[str, Any]:
    rows = await asyncio.to_thread(repository.list_battles, user, limit)
    names = {s.key: s.name for s in STRATEGIES.values()}
    return jsonable({"battles": [battle_header(r) | {"winner": names.get(r["winner_key"])} for r in rows]})


@router.get("/battles/latest", summary="Your newest finished battle")
async def latest_battle(user: ArenaUser) -> dict[str, Any] | None:
    run = await asyncio.to_thread(repository.find_battle, user)
    return await battle_payload(run) if run else None


@router.get("/battles/{battle_id}", summary="One battle: progress, or full results")
async def get_battle(battle_id: Annotated[str, Path(pattern=r"^[0-9a-f-]{36}$")], user: ArenaUser) -> dict[str, Any]:
    run = await asyncio.to_thread(repository.find_battle, user, uid=battle_id)
    if run is None:
        raise HTTPException(status_code=404, detail="This battle does not exist.")
    return await battle_payload(run)


@router.get("/season", summary="Your AI season: standings, holdings and every decision")
async def get_season(user: ArenaUser) -> dict[str, Any] | None:
    season = await asyncio.to_thread(repository.latest_season, user)
    if season is None:
        return None
    agents = await asyncio.to_thread(repository.agents_with_decisions, season["id"])
    return jsonable({
        "universe": season["universe"], "capital": float(season["starting_capital"]), "status": season["status"],
        "run_status": season["run_status"], "run_message": season["run_message"], "start_date": season["start_date"],
        "last_market_date": season["last_market_date"], "created_at": season["created_at_utc"],
        "agents": [
            {"key": a["provider"], "name": a["display_name"], "model": a["model"],
             "decisions": [{k: v for k, v in d.items() if k not in {"id", "agent_id"}} for d in reversed(a["decisions"])]}
            for a in agents
        ],
        **await seasons.view(season, agents), "disclaimer": DISCLAIMER,
    })


@router.post("/season", status_code=201, summary="Start an AI season")
async def start_season(request: SeasonRequest, user: ArenaUser) -> dict[str, Any]:
    chosen = [PROVIDERS[key] for key in dict.fromkeys(request.agents)]
    missing = [p for p in chosen if not p.api_key]
    if missing:
        raise HTTPException(status_code=409, detail=" ".join(f"{p.name} is not connected: set {p.key_variable} in backend/.env." for p in missing))
    agents = [{"provider": p.key, "name": p.name, "model": p.model} for p in chosen]
    if not await asyncio.to_thread(repository.create_season, user, request.universe, request.capital, agents):
        raise HTTPException(status_code=409, detail="You already have an active season. End it before starting another.")
    return {"status": "ACTIVE"}


async def active_season(user: int) -> dict[str, Any]:
    season = await asyncio.to_thread(repository.latest_season, user)
    if season is None or season["status"] != "ACTIVE":
        raise HTTPException(status_code=404, detail="There is no active AI season.")
    return season


@router.post("/season/decide", status_code=202, summary="Update prices and ask each model for today's decision")
async def decide(user: ArenaUser) -> dict[str, Any]:
    if not await seasons.start_round(await active_season(user)):
        raise HTTPException(status_code=409, detail="The models are already deciding.")
    return {"run_status": "RUNNING"}


@router.post("/season/end", summary="End your AI season and keep its results")
async def end_season(user: ArenaUser) -> dict[str, Any]:
    await active_season(user)
    if not await asyncio.to_thread(repository.end_season, user):
        raise HTTPException(status_code=409, detail="Wait until the current round finishes.")
    return {"status": "ENDED"}
