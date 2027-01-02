from __future__ import annotations

import hashlib

import pytest

from app import auth, security, users
from app.db import transaction

LOGIN = "/api/v1/auth/login"
DEMO = {"email": "demo@quantx.local", "password": "Test@1234"}


def test_password_hashes():
    encoded = security.hash_password("correct horse")
    assert encoded != security.hash_password("correct horse") and len(encoded) <= 255
    assert security.verify_password("correct horse", encoded)
    assert not security.verify_password("wrong", encoded)
    old = hashlib.md5(b"old").hexdigest()
    assert security.verify_password("old", old) and security.needs_upgrade(old) and not security.needs_upgrade(encoded)
    for broken in (None, "", "x", "scrypt$1$2", "scrypt$a$b$c$d$e", "z" * 32):
        assert not security.verify_password("x", broken)


def test_throttle_limits_and_resets(monkeypatch):
    clock = {"now": 1000.0}
    monkeypatch.setattr(security.time, "monotonic", lambda: clock["now"])
    throttle = security.LoginThrottle()
    for _ in range(5):
        assert throttle.seconds_to_wait("a", "1") == 0
        throttle.failed("a", "1")
    assert throttle.seconds_to_wait("a", "1") > 800
    assert throttle.seconds_to_wait("a", "2") == 0 and throttle.seconds_to_wait("b", "1") == 0
    for n in range(25):
        throttle.failed(f"user{n}", "1")
    assert throttle.seconds_to_wait("new", "1") > 0
    clock["now"] += security.LoginThrottle.WINDOW + 1
    assert throttle.seconds_to_wait("a", "1") == 0


@pytest.mark.parametrize("change", [{"QUANTX_AUTH_SECRET": "short"}, {"MYSQL_USER": "root"}, {"MYSQL_PASSWORD": ""}, {"QUANTX_ALLOWED_ORIGINS": "*"}])
def test_production_refuses_unsafe_settings(monkeypatch, change):
    good = {"QUANTX_ENV": "production", "QUANTX_AUTH_SECRET": "x" * 40, "MYSQL_USER": "quantx", "MYSQL_PASSWORD": "p",
            "QUANTX_ALLOWED_ORIGINS": "https://quantx.example"}
    for name, value in good.items():
        monkeypatch.setenv(name, value)
    security.check_production_settings()
    for name, value in change.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(RuntimeError, match="Not safe for production"):
        security.check_production_settings()


@pytest.fixture
def fresh(env, monkeypatch):
    monkeypatch.setattr(auth, "throttle", security.LoginThrottle())
    auth._active_until.clear()
    return env


def stored_hash(email: str) -> str:
    with transaction() as cursor:
        cursor.execute("SELECT password_hash FROM app_users WHERE email = %s", (email,))
        return cursor.fetchone()["password_hash"]


def test_login_upgrades_md5_and_keeps_working(fresh):
    with transaction() as cursor:
        cursor.execute("UPDATE app_users SET password_hash = MD5('Test@1234') WHERE email = %s", (DEMO["email"],))
    assert fresh.client.post(LOGIN, json=DEMO).status_code == 200
    assert stored_hash(DEMO["email"]).startswith("scrypt$")
    assert fresh.client.post(LOGIN, json=DEMO).status_code == 200


def test_repeated_wrong_passwords_are_blocked(fresh):
    wrong = DEMO | {"password": "nope"}
    assert [fresh.client.post(LOGIN, json=wrong).status_code for _ in range(5)] == [401] * 5
    blocked = fresh.client.post(LOGIN, json=DEMO)
    assert blocked.status_code == 429 and int(blocked.headers["retry-after"]) > 0


def test_demo_account_is_blocked_in_production(fresh, monkeypatch):
    monkeypatch.setenv("QUANTX_ENV", "production")
    assert fresh.client.post(LOGIN, json=DEMO).status_code == 401
    assert fresh.client.get("/api/v1/auth/me").status_code == 401


def test_account_lifecycle(fresh):
    with pytest.raises(ValueError):
        users.save_user("person@example.com", "short")
    users.save_user("Person@Example.com", "a long password", "Person")
    login = fresh.client.post(LOGIN, json={"email": "person@example.com", "password": "a long password"})
    headers = {"Authorization": "Bearer " + login.json()["access_token"]}
    assert fresh.client.get("/api/v1/auth/me", headers=headers).json() == {"email": "person@example.com"}
    assert users.disable_user("person@example.com")
    auth._active_until.clear()
    assert fresh.client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_health_and_headers(env, monkeypatch):
    response = env.client.get("/api/v1/health")
    assert (response.json()["status"], response.json()["database"]) == ("UP", "UP")
    assert response.headers["x-content-type-options"] == "nosniff" and response.headers["cache-control"] == "no-store"
    monkeypatch.setenv("MYSQL_PORT", "1")
    assert env.client.get("/api/v1/health").json()["database"] == "DOWN"
