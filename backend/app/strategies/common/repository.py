"""MySQL persistence for definitions, configurations, executions, rankings, signals and reports."""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from typing import Any

from app.db import transaction
from app.strategies.common.base import NEUTRAL, StockResult, StrategyService

# Version 1.0 rows in trading_strategies are the original arena baselines and stay untouched.
STRATEGY_VERSION = "2.0"
STALE_RUN_AFTER = timedelta(hours=2)
SORTABLE = {
    "rank": "r.rank_position", "score": "r.score", "symbol": "i.symbol", "company": "i.name",
    "price": "r.close_price", "signal": "r.signal_direction",
}


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def json_default(value: Any) -> str:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    raise TypeError(f"Cannot store {type(value).__name__}")


def to_json(value: Any) -> str:
    return json.dumps(value, default=json_default, sort_keys=True, allow_nan=False)


def parameters_hash(parameters: dict[str, Any]) -> str:
    return hashlib.sha256(to_json(parameters).encode()).hexdigest()


def strategy_row_id(cursor, strategy: StrategyService) -> int:
    find = "SELECT id FROM trading_strategies WHERE strategy_key = %s AND version = %s"
    key = (strategy.key.upper(), STRATEGY_VERSION)
    cursor.execute(find, key)
    row = cursor.fetchone()
    if row is None:
        cursor.execute(
            "INSERT IGNORE INTO trading_strategies (strategy_key, version, display_name, description, default_parameters)"
            " VALUES (%s, %s, %s, %s, %s)",
            (*key, strategy.name, strategy.description, to_json(strategy.params_model().model_dump())),
        )
        cursor.execute(find + " FOR UPDATE", key)
        row = cursor.fetchone()
    return row["id"]


def user_id(email: str) -> int | None:
    with transaction() as cursor:
        cursor.execute("SELECT id FROM app_users WHERE email = %s", (email,))
        row = cursor.fetchone()
        return row["id"] if row else None


# ---------- configuration ----------

def load_config(strategy: StrategyService, user: int | None) -> dict[str, Any] | None:
    if user is None:
        return None
    with transaction() as cursor:
        cursor.execute(
            "SELECT parameters FROM strategy_configurations WHERE user_id = %s AND strategy_id = %s",
            (user, strategy_row_id(cursor, strategy)),
        )
        row = cursor.fetchone()
        return json.loads(row["parameters"]) if row else None


def save_config(strategy: StrategyService, user: int, parameters: dict[str, Any]) -> None:
    with transaction() as cursor:
        cursor.execute(
            "INSERT INTO strategy_configurations (user_id, strategy_id, parameters) VALUES (%s, %s, %s)"
            " ON DUPLICATE KEY UPDATE parameters = VALUES(parameters)",
            (user, strategy_row_id(cursor, strategy), to_json(parameters)),
        )


def delete_config(strategy: StrategyService, user: int) -> None:
    with transaction() as cursor:
        cursor.execute(
            "DELETE FROM strategy_configurations WHERE user_id = %s AND strategy_id = %s",
            (user, strategy_row_id(cursor, strategy)),
        )


# ---------- executions ----------

def create_execution(
    strategy: StrategyService, uid: str, user: int | None, universe: str,
    parameters: dict[str, Any], as_of: date | None, adjusted: bool,
) -> int:
    with transaction() as cursor:
        cursor.execute(
            "INSERT INTO strategy_executions (execution_uid, strategy_id, user_id, universe, requested_as_of,"
            " adjusted_prices, parameters, parameters_hash, started_at_utc) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (uid, strategy_row_id(cursor, strategy), user, universe, as_of, adjusted,
             to_json(parameters), parameters_hash(parameters), utc_now()),
        )
        return cursor.lastrowid


def update_progress(execution_id: int, processed: int, total: int, source: str) -> None:
    with transaction() as cursor:
        cursor.execute(
            "UPDATE strategy_executions SET processed_stocks = %s, total_stocks = %s, universe_source = %s WHERE id = %s",
            (processed, total, source[:80], execution_id),
        )


def fail_execution(execution_id: int, message: str, errors: list[dict[str, str]] | None = None) -> None:
    with transaction() as cursor:
        cursor.execute(
            "UPDATE strategy_executions SET status = 'FAILED', failed_stocks = %s, error_details = %s,"
            " completed_at_utc = %s WHERE id = %s",
            (len(errors or []), to_json({"message": message, "stocks": errors or []}), utc_now(), execution_id),
        )


def fail_interrupted(all_running: bool = False) -> int:
    """Close runs that can no longer finish: every one at start-up, otherwise only very old ones."""
    cutoff = utc_now() if all_running else utc_now() - STALE_RUN_AFTER
    with transaction() as cursor:
        return cursor.execute(
            "UPDATE strategy_executions SET status = 'FAILED', error_details = %s, completed_at_utc = %s"
            " WHERE status = 'RUNNING' AND started_at_utc <= %s",
            (to_json({"message": "The server stopped before this run finished. Run it again.", "stocks": []}),
             utc_now(), cutoff),
        )


def complete_execution(
    strategy: StrategyService, execution_id: int, ranked: list[StockResult], instruments: dict[str, int],
    errors: list[dict[str, str]], market_date: date, publish_signals: bool,
) -> None:
    """Store rankings, trading signals and the final counts in one transaction.

    Only runs on default parameters publish to trading_signals, so one user's experiment cannot
    change the signals that paper trading reads.
    """
    now = utc_now()
    counts = {name: sum(1 for r in ranked if r.row["direction"] == name) for name in ("BULLISH", "BEARISH", "NEUTRAL")}
    keys = [column.key for column in strategy.columns]
    with transaction() as cursor:
        cursor.executemany(
            "INSERT INTO strategy_rankings (execution_id, instrument_id, rank_position, score, signal_direction,"
            " signal_label, close_price, data_date, metrics) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [
                (execution_id, instruments[r.symbol], position, r.score, r.row["direction"], r.row["label"],
                 r.row["close"], r.row["date"], to_json({key: r.row[key] for key in keys} | {"warnings": r.warnings}))
                for position, r in enumerate(ranked, start=1)
            ],
        )
        if publish_signals:
            _publish_signals(cursor, strategy, ranked, instruments, market_date, now)
        cursor.execute(
            "UPDATE strategy_executions SET status = 'COMPLETED', market_data_date = %s, total_stocks = %s,"
            " processed_stocks = %s, successful_stocks = %s, failed_stocks = %s, bullish_count = %s, bearish_count = %s,"
            " neutral_count = %s, error_details = %s, completed_at_utc = %s WHERE id = %s",
            (market_date, len(ranked) + len(errors), len(ranked) + len(errors), len(ranked), len(errors),
             counts["BULLISH"], counts["BEARISH"], counts["NEUTRAL"],
             to_json({"message": None, "stocks": errors}), now, execution_id),
        )


def _publish_signals(
    cursor, strategy: StrategyService, ranked: list[StockResult], instruments: dict[str, int], market_date: date, now: datetime,
) -> None:
    strategy_id = strategy_row_id(cursor, strategy)
    # trading_signals feeds the existing paper-trading tables, so keep one current row per
    # stock, strategy and market date instead of one per run. Referenced rows are never touched.
    day = datetime(market_date.year, market_date.month, market_date.day)
    cursor.execute(
        "DELETE FROM trading_signals WHERE strategy_id = %s AND timeframe = '1D' AND data_timestamp_utc = %s"
        " AND id NOT IN (SELECT signal_id FROM paper_orders WHERE signal_id IS NOT NULL)",
        (strategy_id, day),
    )
    cursor.execute(
        "SELECT instrument_id FROM trading_signals WHERE strategy_id = %s AND timeframe = '1D'"
        " AND data_timestamp_utc = %s", (strategy_id, day),
    )
    kept = {row["instrument_id"] for row in cursor.fetchall()}
    cursor.executemany(
        "INSERT INTO trading_signals (instrument_id, strategy_id, side, timeframe, generated_at_utc,"
        " data_timestamp_utc, reference_price, score, stop_price, rationale_codes, explanation)"
        " VALUES (%s, %s, %s, '1D', %s, %s, %s, %s, %s, %s, %s)",
        [
            (instruments[r.symbol], strategy_id, "BUY" if r.row["direction"] == "BULLISH" else "SELL", now, day,
             r.row["close"], r.score, r.row.get("stop_loss"), to_json([r.row["direction"]]), r.row["label"])
            for r in ranked
            if r.row["direction"] != NEUTRAL and instruments[r.symbol] not in kept
        ],
    )


def _decode(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row:
        row["parameters"] = json.loads(row["parameters"])
        row["error_details"] = json.loads(row["error_details"]) if row["error_details"] else {"message": None, "stocks": []}
        row["adjusted_prices"] = bool(row["adjusted_prices"])
    return row


def get_execution(strategy: StrategyService, uid: str) -> dict[str, Any] | None:
    with transaction() as cursor:
        cursor.execute(
            "SELECT * FROM strategy_executions WHERE execution_uid = %s AND strategy_id = %s",
            (uid, strategy_row_id(cursor, strategy)),
        )
        return _decode(cursor.fetchone())


def latest_execution(strategy: StrategyService, universe: str, user: int | None) -> dict[str, Any] | None:
    """The user's newest completed run, or anyone's when they have none."""
    with transaction() as cursor:
        cursor.execute(
            "SELECT * FROM strategy_executions WHERE strategy_id = %s AND universe = %s AND status = 'COMPLETED'"
            " ORDER BY (user_id <=> %s) DESC, completed_at_utc DESC, id DESC LIMIT 1",
            (strategy_row_id(cursor, strategy), universe, user),
        )
        return _decode(cursor.fetchone())


def find_running(strategy: StrategyService, universe: str, parameters: dict[str, Any], as_of: date | None) -> dict | None:
    with transaction() as cursor:
        cursor.execute(
            "SELECT * FROM strategy_executions WHERE strategy_id = %s AND universe = %s AND parameters_hash = %s"
            " AND requested_as_of <=> %s AND status = 'RUNNING' ORDER BY id DESC LIMIT 1",
            (strategy_row_id(cursor, strategy), universe, parameters_hash(parameters), as_of),
        )
        return _decode(cursor.fetchone())


def find_reusable(
    strategy: StrategyService, universe: str, parameters: dict[str, Any], market_date: date, adjusted: bool, user: int | None,
) -> dict | None:
    """A run with the same inputs on the same market date, whose result would be identical."""
    with transaction() as cursor:
        cursor.execute(
            "SELECT * FROM strategy_executions WHERE strategy_id = %s AND universe = %s AND parameters_hash = %s"
            " AND market_data_date = %s AND adjusted_prices = %s AND user_id <=> %s AND status = 'COMPLETED'"
            " ORDER BY id DESC LIMIT 1",
            (strategy_row_id(cursor, strategy), universe, parameters_hash(parameters), market_date, adjusted, user),
        )
        return _decode(cursor.fetchone())


def list_executions(strategy: StrategyService, universe: str, limit: int) -> list[dict[str, Any]]:
    with transaction() as cursor:
        cursor.execute(
            "SELECT * FROM strategy_executions WHERE strategy_id = %s AND universe = %s ORDER BY id DESC LIMIT %s",
            (strategy_row_id(cursor, strategy), universe, limit),
        )
        return [_decode(row) for row in cursor.fetchall()]


# ---------- rankings ----------

def _ranking_row(row: dict[str, Any]) -> dict[str, Any]:
    metrics = json.loads(row["metrics"])
    warnings = metrics.pop("warnings", [])
    return {
        "rank": row["rank_position"], "symbol": row["symbol"], "company": row["name"],
        "price": float(row["close_price"]), "date": row["data_date"], "score": float(row["score"]),
        "signal": row["signal_direction"], "signal_label": row["signal_label"],
        "metrics": metrics, "warnings": warnings,
    }


def rankings(
    execution_id: int, *, page: int = 1, page_size: int | None = None, sort: str = "rank", descending: bool = False,
    search: str = "", signal: str | None = None, metric_keys: tuple[str, ...] = (),
) -> tuple[int, list[dict[str, Any]]]:
    if sort in SORTABLE:
        order = SORTABLE[sort]
    elif sort in metric_keys:  # only names declared by the strategy reach the SQL text
        raw = f"JSON_UNQUOTE(JSON_EXTRACT(r.metrics, '$.{sort}'))"
        order = f"{raw} + 0 {'DESC' if descending else 'ASC'}, {raw}"
    else:
        raise ValueError(f"Cannot sort by '{sort}'")
    where, values = "r.execution_id = %s", [execution_id]
    if search:
        pattern = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        where += " AND (i.symbol LIKE %s OR i.name LIKE %s)"
        values += [pattern, pattern]
    if signal:
        where += " AND r.signal_direction = %s"
        values.append(signal)
    source = f"FROM strategy_rankings r JOIN instruments i ON i.id = r.instrument_id WHERE {where}"
    limit = ""
    limits: list[int] = []
    if page_size:
        limit, limits = " LIMIT %s OFFSET %s", [page_size, (page - 1) * page_size]
    with transaction() as cursor:
        cursor.execute(f"SELECT COUNT(*) AS total {source}", values)
        total = cursor.fetchone()["total"]
        cursor.execute(
            f"SELECT r.*, i.symbol, i.name {source} ORDER BY {order} {'DESC' if descending else 'ASC'}, r.rank_position{limit}",
            values + limits,
        )
        return total, [_ranking_row(row) for row in cursor.fetchall()]


def instrument(symbol: str) -> dict[str, Any] | None:
    with transaction() as cursor:
        cursor.execute("SELECT id, symbol, name FROM instruments WHERE exchange_code = 'NSE' AND symbol = %s", (symbol,))
        return cursor.fetchone()


# ---------- reports ----------

def record_report(execution_id: int, user: int | None, fmt: str, file_name: str, content: bytes) -> None:
    with transaction() as cursor:
        cursor.execute(
            "INSERT INTO strategy_reports (execution_id, user_id, report_format, file_name, file_size, sha256,"
            " generated_at_utc) VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (execution_id, user, fmt, file_name, len(content), hashlib.sha256(content).hexdigest(), utc_now()),
        )
