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

Start the API:

~~~powershell
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
~~~

Swagger: http://127.0.0.1:8001/docs. Sign in with `demo@quantx.local` and `Test@1234`.

## Authentication

`POST /api/v1/auth/login` queries MySQL table `quantx_ai.app_users`. The demo password is stored as MD5 per project request; MD5 is weak and must not be used for real accounts. Login returns a signed bearer token that expires in 12 hours. `GET /api/v1/auth/me` validates the token. Market, indicator, and strategy routes require it.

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

Daily prices are EOD, not live. Current index membership is used, which can introduce survivorship bias in historical evaluation. TejHQ data rights and quotas apply.
