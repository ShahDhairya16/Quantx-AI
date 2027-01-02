"""MySQL storage for battles, seasons, agents and decisions."""

from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timedelta
from typing import Any

from app.db import transaction
from app.strategies.common.repository import parameters_hash, strategy_row_id, to_json, utc_now
from app.strategies.registry import STRATEGIES

STALE_DECISION_RUN = timedelta(minutes=30)
INTERRUPTED = "The server stopped before this finished. Run it again."


def _json(row: dict[str, Any], *keys: str) -> dict[str, Any]:
    for key in keys:
        row[key] = json.loads(row[key]) if row.get(key) else None
    return row


# ---------- battles ----------

def create_battle(user: int, parameters: dict[str, Any], rule: str, adjusted: bool, total: int) -> str:
    uid = str(uuid.uuid4())
    with transaction() as cursor:
        cursor.execute(
            "INSERT INTO arena_runs (run_uid, user_id, market, universe, interval_code, start_date, end_date,"
            " starting_capital, fee_rate, slippage_rate, scoring_rule, status, parameters, parameters_hash,"
            " adjusted_prices, stage, total_steps, created_at_utc)"
            " VALUES (%s, %s, 'INDIA', %s, '1D', %s, %s, %s, %s, %s, %s, 'RUNNING', %s, %s, %s, 'Loading prices', %s, %s)",
            (uid, user, parameters["universe"], parameters["start_date"], parameters["end_date"], parameters["capital"],
             parameters["cost_bps_per_side"] / 10_000, parameters["slippage_bps_per_side"] / 10_000, rule,
             to_json(parameters), parameters_hash(parameters), adjusted, total, utc_now()),
        )
    return uid


def battle_progress(uid: str, stage: str, processed: int, total: int) -> None:
    with transaction() as cursor:
        cursor.execute("UPDATE arena_runs SET stage = %s, processed_steps = %s, total_steps = %s WHERE run_uid = %s",
                       (stage, processed, total, uid))


def fail_battle(uid: str, message: str) -> None:
    with transaction() as cursor:
        cursor.execute("UPDATE arena_runs SET status = 'FAILED', error_detail = %s, completed_at_utc = %s WHERE run_uid = %s",
                       (message[:1000], utc_now(), uid))


def fail_interrupted() -> None:
    """At start-up nothing can still be running."""
    with transaction() as cursor:
        cursor.execute("UPDATE arena_runs SET status = 'FAILED', error_detail = %s, completed_at_utc = %s"
                       " WHERE status = 'RUNNING' AND run_uid IS NOT NULL", (INTERRUPTED, utc_now()))
        cursor.execute("UPDATE arena_seasons SET run_status = 'FAILED', run_message = %s WHERE run_status = 'RUNNING'",
                       (INTERRUPTED,))


def complete_battle(uid: str, summary: dict[str, Any], contestants: list[dict[str, Any]], dates: tuple[date, date]) -> None:
    with transaction() as cursor:
        cursor.execute("SELECT id FROM arena_runs WHERE run_uid = %s", (uid,))
        run_id = cursor.fetchone()["id"]
        for item in contestants:  # one insert each keeps every packet small
            m, strategy = item["metrics"], STRATEGIES.get(item["key"])
            details = {k: v for k, v in item.items() if k not in {"equity", "trades"}}
            cursor.execute(
                "INSERT INTO arena_results (arena_run_id, strategy_id, contestant_key, total_return, max_drawdown, win_rate,"
                " trade_count, score, rank_position, metrics, equity_curve, trades)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (run_id, strategy_row_id(cursor, strategy) if strategy else None, item["key"], m["total_return_pct"],
                 m["max_drawdown_pct"], m["win_rate_pct"], m["trade_count"],
                 item["score"]["total"] if item["score"] else None, item["rank"],
                 to_json(details), to_json(item["equity"]), to_json(item["trades"])),
            )
        cursor.execute(
            "UPDATE arena_runs SET status = 'COMPLETED', stage = NULL, processed_steps = total_steps, summary = %s,"
            " start_date = %s, end_date = %s, completed_at_utc = %s WHERE id = %s",
            (to_json(summary), *dates, utc_now(), run_id),
        )


def _battle(row: dict[str, Any] | None) -> dict[str, Any] | None:
    return _json(row, "parameters", "summary") if row else None


def find_battle(user: int, *, uid: str | None = None, params: dict[str, Any] | None = None, adjusted: bool = False,
                statuses: tuple[str, ...] = ("COMPLETED",)) -> dict[str, Any] | None:
    where, values = "user_id = %s AND run_uid IS NOT NULL", [user]
    if uid:
        where += " AND run_uid = %s"
        values.append(uid)
    else:
        where += f" AND status IN ({', '.join(['%s'] * len(statuses))})"
        values += statuses
    if params is not None:
        where += " AND parameters_hash = %s AND adjusted_prices = %s"
        values += [parameters_hash(params), adjusted]
    with transaction() as cursor:
        cursor.execute(f"SELECT * FROM arena_runs WHERE {where} ORDER BY id DESC LIMIT 1", values)
        return _battle(cursor.fetchone())


def list_battles(user: int, limit: int) -> list[dict[str, Any]]:
    with transaction() as cursor:
        cursor.execute(
            "SELECT r.*, w.contestant_key AS winner_key FROM arena_runs r LEFT JOIN arena_results w"
            " ON w.arena_run_id = r.id AND w.rank_position = 1"
            " WHERE r.user_id = %s AND r.run_uid IS NOT NULL ORDER BY r.id DESC LIMIT %s", (user, limit))
        return [_battle(row) for row in cursor.fetchall()]


def battle_results(run_id: int) -> list[dict[str, Any]]:
    with transaction() as cursor:
        cursor.execute("SELECT metrics, equity_curve, trades FROM arena_results WHERE arena_run_id = %s"
                       " ORDER BY rank_position IS NULL, rank_position, id", (run_id,))
        return [
            json.loads(row["metrics"]) | {"equity": json.loads(row["equity_curve"]), "trades": json.loads(row["trades"])}
            for row in cursor.fetchall()
        ]


# ---------- seasons ----------

def create_season(user: int, universe: str, capital: float, agents: list[dict[str, str]]) -> bool:
    """False when the user already has an active season."""
    with transaction() as cursor:
        cursor.execute("SELECT id FROM app_users WHERE id = %s FOR UPDATE", (user,))  # serialises two clicks
        cursor.execute("SELECT id FROM arena_seasons WHERE user_id = %s AND status = 'ACTIVE'", (user,))
        if cursor.fetchone():
            return False
        cursor.execute("INSERT INTO arena_seasons (season_uid, user_id, universe, starting_capital, created_at_utc)"
                       " VALUES (%s, %s, %s, %s, %s)", (str(uuid.uuid4()), user, universe, capital, utc_now()))
        season = cursor.lastrowid
        cursor.executemany("INSERT INTO arena_agents (season_id, provider, display_name, model) VALUES (%s, %s, %s, %s)",
                           [(season, a["provider"], a["name"], a["model"]) for a in agents])
        return True


def latest_season(user: int) -> dict[str, Any] | None:
    with transaction() as cursor:
        cursor.execute("SELECT * FROM arena_seasons WHERE user_id = %s ORDER BY (status = 'ACTIVE') DESC, id DESC LIMIT 1", (user,))
        return cursor.fetchone()


def active_seasons() -> list[dict[str, Any]]:
    with transaction() as cursor:
        cursor.execute("SELECT * FROM arena_seasons WHERE status = 'ACTIVE' ORDER BY id")
        return list(cursor.fetchall())


def end_season(user: int) -> bool:
    with transaction() as cursor:
        return cursor.execute("UPDATE arena_seasons SET status = 'ENDED', ended_at_utc = %s"
                              " WHERE user_id = %s AND status = 'ACTIVE' AND run_status <> 'RUNNING'", (utc_now(), user)) > 0


def claim_decision_run(season_id: int) -> bool:
    """One decision round at a time, even across the API and the scheduled command."""
    now = utc_now()
    with transaction() as cursor:
        return cursor.execute(
            "UPDATE arena_seasons SET run_status = 'RUNNING', run_message = 'Updating prices', run_started_at_utc = %s"
            " WHERE id = %s AND status = 'ACTIVE' AND (run_status <> 'RUNNING' OR run_started_at_utc < %s)",
            (now, season_id, now - STALE_DECISION_RUN)) > 0


def update_season(season_id: int, **values: Any) -> None:
    allowed = {"run_status", "run_message", "start_date", "last_market_date"}
    assert set(values) <= allowed
    assignments = ", ".join(f"{name} = %s" for name in values)
    with transaction() as cursor:
        cursor.execute(f"UPDATE arena_seasons SET {assignments} WHERE id = %s", (*values.values(), season_id))


def agents_with_decisions(season_id: int) -> list[dict[str, Any]]:
    with transaction() as cursor:
        cursor.execute("SELECT * FROM arena_agents WHERE season_id = %s ORDER BY id", (season_id,))
        agents = list(cursor.fetchall())
        cursor.execute("SELECT d.* FROM arena_decisions d JOIN arena_agents a ON a.id = d.agent_id WHERE a.season_id = %s"
                       " ORDER BY d.market_date, d.id", (season_id,))
        rows = [_json(row, "orders", "rejected") for row in cursor.fetchall()]
    for agent in agents:
        agent["decisions"] = [row for row in rows if row["agent_id"] == agent["id"]]
    return agents


def save_decision(agent_id: int, market_date: date, *, status: str, outlook: str = "", orders: list | None = None,
                  rejected: list | None = None, usage: dict[str, int | None] | None = None, latency_ms: int | None = None,
                  error: str | None = None, decided_at: datetime | None = None) -> None:
    """Insert, or replace a failed attempt. A successful decision can never be replaced."""
    usage = usage or {}
    with transaction() as cursor:
        cursor.execute(
            "INSERT INTO arena_decisions (agent_id, market_date, status, outlook, orders, rejected, input_tokens,"
            " output_tokens, latency_ms, error_detail, decided_at_utc) VALUES (%s, %s, 'FAILED', '', '[]', '[]', NULL, NULL, NULL,"
            " NULL, %s) ON DUPLICATE KEY UPDATE attempts = IF(status = 'FAILED', attempts + 1, attempts)",
            (agent_id, market_date, utc_now()))
        cursor.execute(
            "UPDATE arena_decisions SET outlook = %s, orders = %s, rejected = %s, input_tokens = %s, output_tokens = %s,"
            " latency_ms = %s, error_detail = %s, decided_at_utc = %s, status = %s"
            " WHERE agent_id = %s AND market_date = %s AND status = 'FAILED'",
            (outlook[:1000], to_json(orders or []), to_json(rejected or []), usage.get("input"), usage.get("output"),
             latency_ms, error[:500] if error else None, decided_at or utc_now(), status, agent_id, market_date))
