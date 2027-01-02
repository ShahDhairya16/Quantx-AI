from __future__ import annotations

import asyncio
import json
import time
from datetime import date, datetime

import httpx
import pytest

from app.arena import llm
from app.arena.battles import run_battle
from app.arena.decisions import check_orders, decision_deadline, parse_answer
from app.arena.portfolio import BuyAndHold, DecisionPolicy, Order, Settings, StrategyPolicy, simulate
from app.arena.scoring import score
from app.market_data import Bar
from app.strategies.common.calendar import IST
from app.strategies.registry import STRATEGIES
from tests.helpers import make_bars, random_walk, sessions

DAYS = sessions(date(2026, 12, 31), 6)
FREE = Settings(capital=1000, cost_bps_per_side=0, slippage_bps_per_side=0)


def flat(prices: list[tuple[float, float, float]]) -> dict[date, Bar]:
    """(open, low, close) per day."""
    return {d: Bar(d, o, max(o, c), low, c, 1, c, True) for d, (o, low, c) in zip(DAYS, prices)}


BARS = {"A": flat([(10, 10, 10), (20, 20, 20), (30, 30, 30), (40, 40, 40), (50, 50, 50), (60, 60, 60)]),
        "B": flat([(10, 10, 10)] * 6)}


# ---------- simulator ----------

def test_decisions_fill_at_the_next_open():
    policy = DecisionPolicy({DAYS[0]: [Order("A", "BUY", 0.5)], DAYS[2]: [Order("A", "SELL")]})
    sim = simulate(DAYS, BARS, policy, FREE)
    trade = sim.trades[0]
    assert (trade["entry_price"], trade["exit_price"], trade["quantity"], trade["net_pnl"]) == (20, 40, 25, 500)
    assert sim.equity == [1000, 1000, 1250, 1500, 1500, 1500]


def test_cash_never_goes_negative_and_costs_are_charged():
    policy = DecisionPolicy({DAYS[0]: [Order("A", "BUY", 0.9), Order("B", "BUY", 0.9)]})
    sim = simulate(DAYS, BARS, policy, Settings(capital=1000, cost_bps_per_side=100, slippage_bps_per_side=100))
    assert sim.cash >= 0 and sim.fees > 0
    assert set(sim.positions) == {"A", "B"}
    invested = sum(p.quantity * p.entry_price + p.entry_fee for p in sim.positions.values())
    assert sim.cash + invested == pytest.approx(1000)


def test_sales_fund_purchases_on_the_same_day():
    policy = DecisionPolicy({DAYS[0]: [Order("B", "BUY", 1.0)], DAYS[1]: [Order("A", "BUY", 1.0), Order("B", "SELL")]})
    assert set(simulate(DAYS, BARS, policy, FREE).positions) == {"A"}


def test_halted_stock_is_sold_when_it_trades_again():
    gap = {"A": {d: b for d, b in BARS["A"].items() if d != DAYS[2]}, "B": BARS["B"]}
    policy = DecisionPolicy({DAYS[0]: [Order("A", "BUY", 0.5)], DAYS[1]: [Order("A", "SELL")]})
    assert simulate(DAYS, gap, policy, FREE).trades[0]["exit_date"] == DAYS[3]


def test_strategy_policy_uses_best_scores_and_stops():
    row = {"exit": False, "label": "x", "trailing_stop": None}
    signals = {DAYS[0]: {"A": row | {"enter": True, "score": 2, "stop_loss": 15.0}, "B": row | {"enter": True, "score": 1, "stop_loss": None}}}
    assert set(simulate(DAYS, BARS, StrategyPolicy(signals, 1), FREE).positions) == {"A"}
    falling = {"A": flat([(20, 20, 20), (20, 19, 20), (20, 14, 16), (16, 16, 16), (16, 16, 16), (16, 16, 16)])}
    trade = simulate(DAYS, falling, StrategyPolicy(signals, 1), FREE).trades[0]
    assert (trade["exit_price"], trade["exit_reason"]) == (15, "Stop hit")


def test_benchmark_is_the_average_stock():
    sim = simulate(DAYS, BARS, BuyAndHold(["A", "B"]), Settings(capital=1000, cost_bps_per_side=0, slippage_bps_per_side=0, fractional=True))
    assert sim.equity[-1] == pytest.approx(500 * 60 / 20 + 500)


def test_unadjusted_split_while_held_is_flagged():
    split = {"A": {d: Bar(d, p, p, p, p, 1, p, False) for d, p in zip(DAYS, [100, 100, 100, 50, 50, 50])}}
    sim = simulate(DAYS, split, DecisionPolicy({DAYS[0]: [Order("A", "BUY", 0.5)]}), FREE)
    assert len(sim.warnings) == 1 and "split" in sim.warnings[0]


def test_score_follows_the_published_rule():
    assert score(10, 10, 0, 0) == {"return": 20, "sharpe": 10, "drawdown": 30, "total": 60}
    assert score(50, 0, 5, 0)["total"] == 100
    assert score(-50, 0, -5, -60)["total"] == 0


def battle(end: date = date(2026, 12, 31), **changes):
    series = {f"S{n}": make_bars(random_walk(n, 900), date(2026, 12, 31)) for n in range(1, 9)}
    parameters = {"contestants": list(STRATEGIES), "start_date": date(2026, 7, 1), "end_date": end, "capital": 1_000_000.0,
                  "max_positions": 4, "cost_bps_per_side": 15.0, "slippage_bps_per_side": 5.0} | changes
    return run_battle(series, parameters)


def test_battle_is_reproducible_and_consistent():
    result = battle()
    assert result == battle()
    dates = result["summary"]["dates"]
    for item in result["contestants"]:
        assert len(item["equity"]) == len(dates)
        final = item["equity"][-1]
        assert item["metrics"]["total_return_pct"] == pytest.approx((final / 1_000_000 - 1) * 100, abs=1e-4)
        if item["score"]:
            assert item["score"]["total"] == pytest.approx(sum(item["score"][k] for k in ("return", "sharpe", "drawdown")))
        assert all(dates[0] < t["entry_date"] <= t["exit_date"] <= dates[-1] for t in item["trades"])
    totals = [c["score"]["total"] for c in result["contestants"] if c["score"]]
    assert totals == sorted(totals, reverse=True)
    assert result["contestants"][-1]["key"] == "market" and result["summary"]["why"]


def test_battle_has_no_look_ahead():
    """Ending earlier must give exactly the same first part of the story."""
    short, full = battle(end=date(2026, 10, 30)), battle()
    curves = {c["key"]: c["equity"] for c in full["contestants"]}
    for item in short["contestants"]:
        assert item["equity"] == curves[item["key"]][: len(item["equity"])]


def test_luck_check_repeats_the_battle_from_later_starts():
    result = battle()
    strategies = [c for c in result["contestants"] if not c["is_benchmark"]]
    assert sum(c["luck"]["wins"] for c in strategies) == 5
    for item in strategies:
        assert item["luck"]["low_pct"] <= item["metrics"]["total_return_pct"] <= item["luck"]["high_pct"]
    later = battle(start_date=result["summary"]["dates"][2])
    returns = {c["key"]: c["metrics"]["total_return_pct"] for c in later["contestants"]}
    assert all(c["luck"]["low_pct"] - 1e-9 <= returns[c["key"]] <= c["luck"]["high_pct"] + 1e-9 for c in strategies)


# ---------- AI answers ----------

def holding(symbol="A"):
    return simulate(DAYS[:2], BARS, DecisionPolicy({DAYS[0]: [Order(symbol, "BUY", 0.5)]}), FREE)


def test_answers_are_parsed_leniently_but_need_orders():
    assert parse_answer('Sure!\n```json\n{"outlook": "x", "orders": []}\n```')["orders"] == []
    for bad in ("no json", "[]", '{"orders": "buy"}', '{"outlook": "x"}'):
        with pytest.raises(ValueError):
            parse_answer(bad)


def test_orders_are_checked_against_the_rules():
    accepted, rejected = check_orders(
        [{"symbol": "b", "action": "buy", "weight_pct": 20, "reason": "ok"},
         {"symbol": "A", "action": "BUY", "weight_pct": 5}, {"symbol": "ZZZ", "action": "BUY", "weight_pct": 5},
         {"symbol": "C", "action": "BUY", "weight_pct": 90}, {"symbol": "C", "action": "SHORT"}, {"symbol": "D", "action": "SELL"},
         "junk", {"symbol": "B", "action": "BUY", "weight_pct": 5}, {"symbol": "E", "action": "BUY", "weight_pct": True}],
        {"A", "B", "C", "E"}, holding())
    assert [(o["symbol"], o["weight_pct"]) for o in accepted] == [("B", 20)]
    problems = {o["problem"] for o in rejected}
    assert {"Already held", "Not in today's list", "Unknown action", "Not held", "Second order for the same stock"} <= problems


def test_cash_limit_counts_sales_first():
    orders = [{"symbol": f"N{i}", "action": "BUY", "weight_pct": 20} for i in range(5)]
    names = {f"N{i}" for i in range(5)}
    accepted, rejected = check_orders(orders, names, holding())
    assert len(accepted) == 2 and {r["problem"] for r in rejected} == {"Not enough cash"}
    accepted, _ = check_orders([*orders, {"symbol": "A", "action": "SELL"}], names, holding())
    assert len(accepted) == 6


def test_deadline_is_the_next_market_open():
    assert decision_deadline(date(2027, 1, 1), frozenset()) == datetime(2027, 1, 4, 9, 15, tzinfo=IST)
    assert decision_deadline(date(2027, 1, 1), frozenset({date(2027, 1, 4)})).date() == date(2027, 1, 5)


BODIES = {
    "nemotron_ultra": {"choices": [{"message": {"reasoning_content": "hm", "content": "ANSWER"}}], "usage": {"prompt_tokens": 5, "completion_tokens": 7}},
    "nemotron_lightning": {"choices": [{"message": {"content": "<think>{}</think>ANSWER"}}], "usage": {"prompt_tokens": 5, "completion_tokens": 7}},
    "claude": {"content": [{"type": "thinking", "thinking": "hm"}, {"type": "text", "text": "ANSWER"}], "usage": {"input_tokens": 5, "output_tokens": 7}},
    "gemini_helium": {"candidates": [{"content": {"parts": [{"text": "hm", "thought": True}, {"text": "ANSWER"}]}}],
               "usageMetadata": {"promptTokenCount": 5, "candidatesTokenCount": 3, "thoughtsTokenCount": 4}},
    "openai": {"output": [{"type": "reasoning", "summary": []}, {"type": "message", "content": [{"type": "output_text", "text": "ANSWER"}]}],
               "usage": {"input_tokens": 5, "output_tokens": 7}},
}


def call(key: str, handler, monkeypatch, api_key="secret-key"):
    provider = llm.PROVIDERS[key]
    monkeypatch.setenv(provider.key_variable, api_key)

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await llm.ask(provider, provider.model, "system", "user", client)

    return asyncio.run(go())


@pytest.mark.parametrize("key", list(BODIES))
def test_each_provider_is_called_and_read_correctly(key, monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        assert any("secret-key" in value for value in request.headers.values()) and "secret-key" not in str(request.url)
        assert "system" in request.content.decode() and "user" in request.content.decode()
        return httpx.Response(200, json=BODIES[key])

    answer = call(key, handler, monkeypatch)
    assert answer.text == "ANSWER" and answer.usage == {"input": 5, "output": 7}


def test_retired_model_is_named(monkeypatch):
    with pytest.raises(llm.ProviderError, match="retired.*ARENA_NEMOTRON_ULTRA_MODEL"):
        call("nemotron_ultra", lambda r: httpx.Response(410, json={}), monkeypatch)


@pytest.mark.parametrize("status", [202, 400, 401, 404, 429, 500])
def test_provider_errors_never_leak_the_key(status, monkeypatch):
    with pytest.raises(llm.ProviderError) as caught:
        call("openai", lambda r: httpx.Response(status, json={"error": "bad key secret-key"}), monkeypatch)
    assert "secret-key" not in str(caught.value)


def test_empty_or_odd_answers_are_errors(monkeypatch):
    for body in ({}, {"content": []}, [1]):
        with pytest.raises(llm.ProviderError):
            call("claude", lambda r, body=body: httpx.Response(200, json=body), monkeypatch)


# ---------- API ----------

def wait_for(env, url: str, field: str) -> dict:
    for _ in range(400):
        state = env.client.get(url).json()
        if state[field] != "RUNNING":
            return state
        time.sleep(0.05)
    raise AssertionError("Did not finish")


def test_battle_api(env):
    assert env.client.get("/api/v1/arena/battles/latest").json() is None
    body = {"start_date": "2026-07-01", "contestants": ["macd", "rsi", "atr"], "max_positions": 3}
    started = env.client.post("/api/v1/arena/battles", json=body)
    assert started.status_code == 202, started.text
    done = wait_for(env, "/api/v1/arena/battles/" + started.json()["battle_id"], "status")
    assert done["status"] == "COMPLETED", done["error"]
    assert done["dates"][-1] == "2026-12-30" and len(done["contestants"]) == 4
    assert all(len(c["equity"]) == len(done["dates"]) for c in done["contestants"])
    again = env.client.post("/api/v1/arena/battles", json=body)
    assert (again.status_code, again.json()["reused"], again.json()["battle_id"]) == (200, True, done["battle_id"])
    assert env.client.get("/api/v1/arena/battles/latest").json() == done
    listed = env.client.get("/api/v1/arena/battles").json()["battles"][0]
    assert listed["winner"] == next(c["name"] for c in done["contestants"] if c["rank"] == 1)
    for bad in ({"start_date": "2026-12-20"}, {"start_date": "2020-01-01"}, {"start_date": "2026-07-01", "contestants": ["rsi"]},
                {"start_date": "2026-07-01", "contestants": ["rsi", "nope"]}):
        assert env.client.post("/api/v1/arena/battles", json=bad).status_code == 422


def test_arena_needs_login(env):
    env.client.headers.pop("Authorization")
    for method, path in (("GET", ""), ("POST", "/battles"), ("GET", "/season"), ("POST", "/season"), ("POST", "/season/decide")):
        assert env.client.request(method, "/api/v1/arena" + path).status_code == 401


@pytest.fixture
def models(monkeypatch):
    """Scripted AI models; no test ever calls a real provider."""
    for provider in llm.PROVIDERS.values():
        monkeypatch.setenv(provider.key_variable, "k")
    answers = {"claude": {"outlook": "Up", "orders": [{"symbol": "AAA", "action": "BUY", "weight_pct": 20, "reason": "r"}]},
               "gemini_helium": {"outlook": "Flat", "orders": []}, "openai": "not json"}
    prompts: dict[str, list[str]] = {}

    async def fake(provider, model, system, user, client):
        prompts.setdefault(provider.key, []).append(user)
        answer = answers[provider.key]
        if isinstance(answer, Exception):
            raise answer
        return llm.Answer(answer if isinstance(answer, str) else json.dumps(answer), {"input": 10, "output": 5}, 42)

    monkeypatch.setattr("app.arena.seasons.ask", fake)
    return answers, prompts


def decide(env) -> dict:
    assert env.client.post("/api/v1/arena/season/decide").status_code == 202
    return wait_for(env, "/api/v1/arena/season", "run_status")


def start(env, agents=("claude", "gemini_helium", "openai")):
    response = env.client.post("/api/v1/arena/season", json={"agents": list(agents)})
    assert response.status_code == 201, response.text


def latest(season: dict, key: str) -> dict:
    return next(a for a in season["agents"] if a["key"] == key)["decisions"][0]


def test_ai_season_from_start_to_finish(env, models):
    answers, prompts = models
    start(env)
    assert env.client.post("/api/v1/arena/season", json={"agents": ["claude"]}).status_code == 409
    season = decide(env)
    assert season["run_message"].startswith("2 of 3 models decided"), season["run_message"]
    assert latest(season, "openai")["status"] == "FAILED"
    assert season["start_date"] == "2026-12-30" and len(season["dates"]) == 1
    assert len(set(tuple(p) for p in prompts.values())) == 1  # identical data for every model

    # The same evening: only the failed model is asked again, and good decisions are final.
    answers["openai"], answers["claude"] = {"outlook": "", "orders": []}, {"outlook": "changed", "orders": []}
    season = decide(env)
    assert latest(season, "openai")["status"] == "OK" and latest(season, "openai")["attempts"] == 2
    assert latest(season, "claude")["outlook"] == "Up" and len(prompts["claude"]) == 1

    # Next day the order has filled at the open and the model sees its holding.
    env.advance(date(2026, 12, 31))
    answers["claude"] = {"outlook": "Out", "orders": [{"symbol": "AAA", "action": "SELL", "reason": "done"}]}
    season = decide(env)
    claude = next(c for c in season["contestants"] if c["key"] == "claude")
    bar = next(b for b in env.provider.series("AAA") if b.date == date(2026, 12, 31))
    assert claude["open_positions"][0]["entry_price"] == pytest.approx(bar.open * 1.0005, rel=1e-6)
    assert '"symbol": "AAA"' in prompts["claude"][1] and claude["score"] is None

    env.advance(date(2027, 1, 1))
    season = decide(env)
    claude = next(c for c in season["contestants"] if c["key"] == "claude")
    assert claude["open_positions"] == [] and claude["trades"][0]["exit_date"] == "2027-01-01"
    assert env.client.post("/api/v1/arena/season/end").json() == {"status": "ENDED"}
    assert env.client.post("/api/v1/arena/season/decide").status_code == 404
    assert env.client.get("/api/v1/arena/season").json()["status"] == "ENDED"


def test_no_decision_after_the_next_open(env, models):
    """Once the market has opened the fill price is public, so a late decision would be cheating."""
    start(env, ["claude"])
    decide(env)
    env.advance(date(2026, 12, 31))
    env.provider.end = date(2026, 12, 30)  # today's close is not published yet
    env.at(9, 20)
    season = decide(env)
    assert "had to be made before 31 Dec, 09:15" in season["run_message"]
    assert len(season["agents"][0]["decisions"]) == 1


def test_model_without_a_key_cannot_join(env, monkeypatch):
    for provider in llm.PROVIDERS.values():
        monkeypatch.delenv(provider.key_variable, raising=False)
    response = env.client.post("/api/v1/arena/season", json={"agents": ["gemini_hydrogen"]})
    assert response.status_code == 409 and "GEMINI_API_KEY" in response.json()["detail"]
    assert not any(p["connected"] for p in env.client.get("/api/v1/arena").json()["providers"])


def test_models_sharing_one_key_compete_separately(env, models):
    answers, prompts = models
    line_up = ("nemotron_ultra", "nemotron_lightning", "gemini_helium", "gemini_hydrogen")
    answers.update({key: {"outlook": key, "orders": []} for key in line_up})
    start(env, line_up)
    season = decide(env)
    assert season["run_message"].startswith("4 of 4 models")
    assert {a["key"]: a["decisions"][0]["outlook"] for a in season["agents"]} == {key: key for key in line_up}
    assert env.client.post("/api/v1/arena/season", json={"agents": ["nope"]}).status_code == 422


def test_attempts_are_limited(env, models):
    answers, prompts = models
    answers["claude"] = llm.ProviderError("down")
    start(env, ["claude"])
    for _ in range(4):
        season = decide(env)
    assert len(prompts["claude"]) == 3 and latest(season, "claude")["attempts"] == 3
