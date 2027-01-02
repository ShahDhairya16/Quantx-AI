# QUANTX AI FastAPI backend

FastAPI API for the educational India-market research simulator. It provides MySQL-backed demo login, EOD market price endpoints, NIFTY universe listing/snapshot routes, separate RSI and Bollinger endpoints, and the RSI/Bollinger strategy.

## Windows PowerShell setup

~~~powershell
cd D:\QUANTX_AI\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
~~~

Run `database/legacy-mysql-schema.sql` and then `database/mysql/002_demo_login.sql` in phpMyAdmin. The `.env.example` defaults use XAMPP on `127.0.0.1:3306`, database `quantx_ai`, and user `root`. Set `MYSQL_PASSWORD` if needed. Generate `QUANTX_AUTH_SECRET` with:

~~~powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
~~~

Create the strategy tables (once, and after each update), then start the API:

~~~powershell
python -m app.migrate
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
~~~

Swagger: http://127.0.0.1:8001/docs. Sign in with `demo@quantx.local` and `Test@1234`.

## Authentication

`POST /api/v1/auth/login` queries MySQL table `quantx_ai.app_users`. Passwords use scrypt; an old MD5 hash is upgraded at its next successful login. The demo account is blocked when `QUANTX_ENV=production`; create real ones with `python -m app.users you@example.com`. Login returns a signed bearer token that expires in 12 hours. `GET /api/v1/auth/me` validates the token. Market, indicator, and strategy routes require it.

## Routes

- `POST /api/v1/auth/login`
- `GET /api/v1/auth/me`
- `GET /api/v1/market/stocks/{symbol}/latest`
- `GET /api/v1/market/stocks/{symbol}/price?date=YYYY-MM-DD`
- `GET /api/v1/market/universes/{universe}/stocks`
- `GET /api/v1/market/universes/{universe}/prices?date=YYYY-MM-DD`
- `GET /api/v1/indicators/rsi/{symbol}?period=14`
- `GET /api/v1/indicators/bollinger/{symbol}?period=20&std_dev=2`
- `GET /api/v1/strategy/universes`
- `POST /api/v1/strategy/rsi-bollinger/scan`
- `POST /api/v1/strategy/rsi-bollinger/backtest`
- `/api/v1/strategies/...` and `/internal/v1/strategies/...`: see [`docs/strategies.md`](../docs/strategies.md)
- `/api/v1/arena/...`: see [`docs/arena.md`](../docs/arena.md)

## Tests

~~~powershell
python -m pip install -r requirements-dev.txt
python -m pytest                                   # calculations only
$env:QUANTX_TEST_MYSQL = "1"; python -m pytest     # plus API tests on MySQL
~~~

The API tests create and drop their own `quantx_ai_pytest` database. They do not touch `quantx_ai` or call TejHQ.

Daily prices are EOD, not live. Current index membership is used, which can introduce survivorship bias in historical evaluation. TejHQ data rights and quotas apply.
