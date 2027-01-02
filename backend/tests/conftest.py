"""API tests need MySQL or MariaDB. They create and drop their own database and never touch quantx_ai.

Set QUANTX_TEST_MYSQL=1 to enable them; MYSQL_HOST, MYSQL_PORT, MYSQL_USER and MYSQL_PASSWORD apply.
"""

from __future__ import annotations

import os
import time
from datetime import date, datetime, time as datetime_time
from pathlib import Path

import pytest

os.environ["QUANTX_AUTH_SECRET"] = "test-only-secret-that-is-long-enough-0123456789"
TEST_DATABASE = "quantx_ai_pytest"
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def database():
    if os.getenv("QUANTX_TEST_MYSQL") != "1":
        pytest.skip("Set QUANTX_TEST_MYSQL=1 to run the API tests against MySQL")
    import app  # noqa: F401  (loads .env before the overrides below)
    from app import migrate
    from app.db import connect

    os.environ["MYSQL_DATABASE"] = TEST_DATABASE
    base = (ROOT / "database" / "legacy-mysql-schema.sql").read_text(encoding="utf-8")
    login = (ROOT / "database" / "mysql" / "002_demo_login.sql").read_text(encoding="utf-8")
    server = connect(database=None, autocommit=True)
    with server.cursor() as cursor:
        cursor.execute(f"DROP DATABASE IF EXISTS {TEST_DATABASE}")
        cursor.execute(f"CREATE DATABASE {TEST_DATABASE} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        cursor.execute(f"USE {TEST_DATABASE}")
        for statement in migrate.split_statements(base) + migrate.split_statements(login):
            if not statement.upper().startswith("CREATE DATABASE"):
                cursor.execute(statement)
    assert migrate.migrate() == ["003_strategy_platform.sql", "004_arena.sql"]
    assert migrate.migrate() == []
    yield
    with server.cursor() as cursor:
        cursor.execute(f"DROP DATABASE {TEST_DATABASE}")
    server.close()


@pytest.fixture
def env(database, monkeypatch):
    """A logged-in client on empty strategy tables, with a fake price provider."""
    from fastapi.testclient import TestClient

    from app.arena import routes as arena_routes, seasons
    from app.db import transaction
    from app.main import app
    from app.strategies import engine
    from app.strategies.common import calendar, price_service, runner as runner_module
    from app.strategies.common.runner import StrategyRunner
    from tests.helpers import FakeProvider

    with transaction() as cursor:
        cursor.execute("SET FOREIGN_KEY_CHECKS = 0")
        for table in ("arena_decisions", "arena_agents", "arena_seasons", "arena_results", "arena_runs", "strategy_reports", "strategy_rankings", "strategy_executions", "strategy_configurations",
                      "trading_signals", "market_candles", "price_sync_state", "universe_members", "instruments"):
            cursor.execute(f"TRUNCATE TABLE {table}")
        cursor.execute("SET FOREIGN_KEY_CHECKS = 1")

    end = date(2026, 12, 30)
    provider = FakeProvider(end, {name: n for n, name in enumerate(["AAA", "BBB", "CCC", "DDD", "M&M"], start=1)})
    monkeypatch.setenv("TEJHQ_REQUESTS_PER_SECOND", "50")
    runner = StrategyRunner(provider)
    for name in ("app.strategies.engine", "app.strategies.routes", "app.strategies.internal_routes", "app.arena.routes", "app.main"):
        monkeypatch.setattr(f"{name}.runner", runner)
    for name in ("battles", "seasons"):
        monkeypatch.setattr(getattr(arena_routes, name), "strategies", runner)
    clock = {"day": end, "time": datetime_time(20, 0)}
    for module in (price_service, runner_module, arena_routes):
        monkeypatch.setattr(module, "latest_expected_session", lambda holidays=frozenset(): clock["day"])
        monkeypatch.setattr(module, "nse_holidays", lambda: frozenset())
    monkeypatch.setattr("app.strategies.routes.nse_holidays", lambda: frozenset())
    monkeypatch.setattr(seasons, "nse_holidays", lambda: frozenset())
    monkeypatch.setattr(seasons, "now_ist", lambda: datetime.combine(clock["day"], clock["time"], tzinfo=calendar.IST))
    assert engine

    class Env:
        def __init__(self, client):
            self.client, self.provider, self.runner = client, provider, runner

        def advance(self, day: date) -> None:
            clock["day"] = provider.end = day
            with transaction() as cursor:  # as if the last check was long ago
                cursor.execute("UPDATE price_sync_state SET synced_at_utc = '2000-01-01'")

        def at(self, hour: int, minute: int = 0) -> None:
            clock["time"] = datetime_time(hour, minute)

        def run(self, key: str, **body) -> dict:
            response = self.client.post(f"/api/v1/strategies/{key}/run", json=body)
            assert response.status_code in (200, 202), response.text
            state = response.json()
            for _ in range(200):
                if state["status"] != "RUNNING":
                    return state | {"reused": response.json()["reused"]}
                time.sleep(0.05)
                state = self.client.get(f"/api/v1/strategies/{key}/executions/{state['execution_id']}").json()
            raise AssertionError("Run did not finish")

    with TestClient(app) as client:
        token = client.post("/api/v1/auth/login", json={"email": "demo@quantx.local", "password": "Test@1234"}).json()
        client.headers["Authorization"] = "Bearer " + token["access_token"]
        yield Env(client)
