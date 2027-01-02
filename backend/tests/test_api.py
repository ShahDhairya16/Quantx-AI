from __future__ import annotations

import csv
import io
from datetime import date

import pytest
from openpyxl import load_workbook

from app.db import transaction
from app.strategies.registry import STRATEGIES

KEYS = list(STRATEGIES)
BASE = "/api/v1/strategies"


def query(sql: str, *values):
    with transaction() as cursor:
        cursor.execute(sql, values)
        return cursor.fetchall()


def test_every_strategy_route_needs_a_token(env):
    paths = env.client.get("/openapi.json").json()["paths"]
    env.client.headers.pop("Authorization")
    checked = 0
    for path, methods in paths.items():
        if "/strategies" not in path:
            continue
        for method in methods:
            url = path.replace("{symbol}", "AAA").replace("{execution_id}", "0" * 36)
            assert env.client.request(method, url).status_code == 401, f"{method} {path}"
            checked += 1
    assert checked > 90


@pytest.mark.parametrize("key", KEYS)
def test_full_flow(env, key):
    empty = env.client.get(f"{BASE}/{key}").json()
    assert empty["latest"] is None and empty["methodology"]
    assert env.client.get(f"{BASE}/{key}/rankings").status_code == 404

    run = env.run(key)
    assert run["status"] == "COMPLETED", run
    assert (run["successful_stocks"], run["failed_stocks"]) == (5, 0)
    assert run["bullish"] + run["bearish"] + run["neutral"] == 5
    assert run["market_data_date"] == "2026-12-30"

    ranked = env.client.get(f"{BASE}/{key}/rankings").json()
    scores = [row["score"] for row in ranked["results"]]
    assert scores == sorted(scores, reverse=True)
    assert [row["rank"] for row in ranked["results"]] == [1, 2, 3, 4, 5]

    overview = env.client.get(f"{BASE}/{key}").json()
    assert overview["metrics"]["strongest"]["symbol"] == ranked["results"][0]["symbol"]

    for row in ranked["results"]:
        detail = env.client.get(f"{BASE}/{key}/stock/{row['symbol'].replace('&', '%26')}").json()
        assert detail["rank"] == row["rank"]
        assert detail["latest"]["score"] == pytest.approx(row["score"], abs=1e-5)
        assert detail["latest"]["signal_label"] == row["signal_label"]
        assert detail["series"][-1]["date"] == "2026-12-30"

    table = list(csv.reader(io.StringIO(env.client.get(f"{BASE}/{key}/report?format=csv").content.decode("utf-8-sig"))))
    assert all(len(line) == len(table[0]) for line in table)
    response = env.client.get(f"{BASE}/{key}/report")
    assert response.headers["content-disposition"] == f'attachment; filename="quantx_{key}_nifty50_2026-12-30.xlsx"'
    book = load_workbook(io.BytesIO(response.content))
    for name in ("Rankings", "Historical Data"):
        assert book[name].freeze_panes and book[name].auto_filter.ref
    assert [row[1] for row in book["Rankings"].iter_rows(min_row=2, values_only=True)] == [r["symbol"] for r in ranked["results"]]
    days = 70 if key == "rsi" else STRATEGIES[key].report_days
    assert book["Historical Data"].max_row == 5 * days + 1
    assert {"Summary", "Methodology", "Not Ranked"} <= set(book.sheetnames)
    assert len(query("SELECT id FROM strategy_reports")) == 2

    body = {"symbol": "AAA", "start_date": "2026-01-01", "end_date": "2026-12-30"}
    tested = env.client.post(f"{BASE}/{key}/backtest", json=body)
    assert tested.status_code == 200, tested.text
    assert set(tested.json()["summary"]) >= {"cagr_pct", "sharpe_ratio", "profit_factor", "average_profit_per_trade"}

    internal = "/internal/v1/strategies/" + key
    again = env.client.post(internal + "/rank", json={}).json()
    assert [r["symbol"] for r in again["results"]] == [r["symbol"] for r in ranked["results"]]
    for path in ("calculate", "signals"):
        assert env.client.post(f"{internal}/{path}", json={"symbol": "AAA"}).status_code == 200
    assert env.client.post(internal + "/backtest", json=body).json()["summary"] == tested.json()["summary"]


def test_rsi_report_layout(env):
    env.run("rsi")
    table = list(csv.reader(io.StringIO(env.client.get(f"{BASE}/rsi/report?format=csv").content.decode("utf-8-sig"))))
    header = table[0]
    closes = [h for h in header if h.startswith("Close")]
    assert len(closes) == 70
    assert "D-69 (" in closes[0] and closes[-1].endswith("D0 (2026-12-30)")
    assert header[73:77] == ["RSI 22", "RSI 44", "RSI 66", "Average RSI"]
    averages = [float(row[76]) for row in table[1:]]
    assert averages == sorted(averages, reverse=True)
    stored = query("SELECT close_price c FROM market_candles m JOIN instruments i ON i.id = m.instrument_id"
                   " WHERE i.symbol = %s ORDER BY timestamp_utc DESC LIMIT 70", table[1][1])
    assert [float(v) for v in table[1][3:73]] == pytest.approx([float(r["c"]) for r in stored][::-1], abs=1e-4)


def test_prices_are_fetched_once_for_all_strategies(env):
    for key in KEYS:
        env.run(key)
    assert sorted(env.provider.calls) == ["AAA", "BBB", "CCC", "DDD", "M&M"]


def test_identical_runs_are_reused_and_force_is_not(env):
    first = env.run("macd")
    assert env.run("macd") | {"reused": False} == first
    assert env.run("macd", force=True)["execution_id"] != first["execution_id"]
    changed = env.run("macd", parameters={"fast_period": 10})
    assert changed["execution_id"] != first["execution_id"] and changed["parameters"]["fast_period"] == 10


def test_new_sessions_use_one_snapshot_per_day(env):
    env.run("atr")
    env.provider.calls.clear()
    env.advance(date(2027, 1, 1))
    run = env.run("atr")
    assert run["market_data_date"] == "2027-01-01"
    assert env.provider.calls == [] and env.provider.snapshots == [date(2026, 12, 31), date(2027, 1, 1)]
    got = query("SELECT COUNT(*) n, MAX(timestamp_utc) d FROM market_candles")[0]
    assert got["n"] % 5 == 0 and got["d"].date() == date(2027, 1, 1)


def test_revised_adjustment_factors_reload_history(env):
    env.provider.api_key = "key"
    assert env.run("ema")["adjusted_prices"] is True
    env.provider.split_factor = 0.5
    env.advance(date(2026, 12, 31))
    env.run("ema")
    rows = query("SELECT DISTINCT ROUND(adj_factor, 6) f FROM market_candles")
    assert [float(r["f"]) for r in rows] == [0.5]


def test_switching_to_adjusted_prices_replaces_raw_history(env):
    env.run("rsi")
    env.provider.api_key = "key"
    assert env.run("rsi")["adjusted_prices"] is True
    assert [r["v"] for r in query("SELECT DISTINCT adjustment_version v FROM market_candles")] == ["TEJHQ_ADJUSTED"]


def test_rate_limit_is_retried_and_unknown_symbol_is_explained(env):
    env.provider.rate_limited_once = {"AAA"}
    env.provider.unknown = {"DDD"}
    run = env.run("donchian")
    assert run["successful_stocks"] == 4
    assert run["failures"] == [{"symbol": "DDD", "error": "TejHQ has no daily bars for DDD"}]


def test_as_of_date_ignores_later_prices(env):
    past = env.run("momentum", as_of_date="2026-10-15")
    assert past["market_data_date"] == "2026-10-15"
    rows = env.client.get(f"{BASE}/momentum/rankings?execution_id={past['execution_id']}").json()["results"]
    assert {row["date"] for row in rows} == {"2026-10-15"}


def broken_nselib():
    raise RuntimeError("NSElib is down")


def test_saved_universe_is_used_when_nse_is_down(env, monkeypatch):
    env.run("rsi")
    env.provider.universe_down = True
    monkeypatch.setattr("app.strategies.common.universe._from_nselib", broken_nselib)
    assert env.run("rsi", force=True)["universe_source"].startswith("Saved list from")


def test_failed_run_says_why(env, monkeypatch):
    env.provider.universe_down = True
    monkeypatch.setattr("app.strategies.common.universe._from_nselib", broken_nselib)
    run = env.run("rsi")
    assert run["status"] == "FAILED" and "NSE Indices is down" in run["error"]
    url = f"{BASE}/rsi/rankings?execution_id={run['execution_id']}"
    assert env.client.get(url).status_code == 409


def test_interrupted_runs_are_closed_at_startup(env):
    from app.strategies.common import repository

    repository.create_execution(STRATEGIES["rsi"], "1" * 36, None, "NIFTY50", {}, None, False)
    assert repository.fail_interrupted() == 0
    assert repository.fail_interrupted(all_running=True) == 1


def test_configuration(env):
    saved = env.client.put(f"{BASE}/ema/config", json={"fast_period": 10}).json()
    assert saved["parameters"]["fast_period"] == 10
    assert env.run("ema")["parameters"]["fast_period"] == 10
    labels = [c["label"] for c in env.client.get(f"{BASE}/ema/rankings").json()["columns"]]
    assert "EMA 10" in labels
    assert env.client.put(f"{BASE}/ema/config", json={"fast_period": 60}).status_code == 422
    assert env.client.delete(f"{BASE}/ema/config").json()["customised"] is False
    assert env.client.get(f"{BASE}/ema/config").json()["parameters"]["fast_period"] == 20


def test_only_default_runs_publish_trading_signals(env):
    env.run("rsi", parameters={"bullish_above": 50, "bearish_below": 50})
    assert query("SELECT id FROM trading_signals") == ()
    run = env.run("rsi")
    env.run("rsi", force=True)
    assert len(query("SELECT id FROM trading_signals")) == run["bullish"] + run["bearish"]


def test_ranking_table_controls(env):
    env.run("macd")
    get = lambda q: env.client.get(f"{BASE}/macd/rankings?{q}")  # noqa: E731
    page = get("page=2&page_size=2").json()
    assert (page["total"], page["pages"], [r["rank"] for r in page["results"]]) == (5, 3, [3, 4])
    values = [r["metrics"]["histogram"] for r in get("sort=histogram&order=desc").json()["results"]]
    assert values == sorted(values, reverse=True)
    assert [r["symbol"] for r in get("search=m%26m").json()["results"]] == ["M&M"]
    assert get("search=%25").json()["total"] == 0
    assert get("signal=BULLISH").json()["total"] == env.client.get(f"{BASE}/macd").json()["latest"]["bullish"]
    assert get("sort=rank;drop").status_code == 422
    assert get("page_size=0").status_code == 422


def test_bad_requests(env):
    post = env.client.post
    assert post(f"{BASE}/rsi/run", json={"universe": "SENSEX"}).status_code == 422
    assert post(f"{BASE}/rsi/run", json={"as_of_date": "2999-01-01"}).status_code == 422
    assert post(f"{BASE}/rsi/run", json={"parameters": {"short_period": 1}}).status_code == 422
    assert env.client.get(f"{BASE}/rsi/report?format=pdf").status_code == 422
    assert env.client.get(f"{BASE}/rsi/report").status_code == 404
    assert env.client.get(f"{BASE}/rsi/stock/NOPE").status_code == 404
    assert env.client.get(f"{BASE}/unknown").status_code == 404
    assert env.client.get(f"{BASE}/rsi/executions/{'0' * 36}").status_code == 404
    assert post("/internal/v1/strategies/rsi/calculate", json={}).status_code == 422
    bars = [{"date": "2026-01-01", "open": 1, "high": 1, "low": 1, "close": 1}]
    short = post("/internal/v1/strategies/rsi/calculate", json={"bars": bars})
    assert short.status_code == 422 and "Needs 70 daily bars" in short.json()["detail"]


def test_database_down_is_a_clear_503(env, monkeypatch):
    monkeypatch.setenv("MYSQL_PORT", "1")
    response = env.client.get(BASE)
    assert response.status_code == 503 and "MySQL is unavailable" in response.json()["detail"]


def test_existing_rsi_bollinger_strategy_is_unchanged(env, monkeypatch):
    from app.strategy import routes

    monkeypatch.setattr(routes, "market_data", env.provider)
    scan = env.client.post("/api/v1/strategy/rsi-bollinger/scan", json={"start_date": "2026-09-01", "end_date": "2026-12-30"})
    assert scan.status_code == 200 and scan.json()["scanned"] == 5
    body = {"symbol": "AAA", "start_date": "2026-01-01", "end_date": "2026-12-30"}
    result = env.client.post("/api/v1/strategy/rsi-bollinger/backtest", json=body)
    assert result.status_code == 200 and "profit_factor" in result.json()["summary"]


def test_stock_page_does_not_wait_for_another_download(env):
    run = env.run("atr")
    env.advance(date(2027, 1, 1))  # newer sessions exist, but this ranking does not need them
    env.client.portal.call(env.runner.prices._sync_lock.acquire)
    try:
        url = f"{BASE}/atr/stock/AAA?execution_id={run['execution_id']}"
        assert env.client.get(url).json()["market_data_date"] == "2026-12-30"
    finally:
        env.client.portal.call(env.runner.prices._sync_lock.release)
