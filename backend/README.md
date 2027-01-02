# QUANTX AI FastAPI backend

FastAPI API for the educational India-market research simulator. It provides Supabase-backed demo login, EOD market price endpoints, NIFTY universe listing/snapshot routes, separate RSI and Bollinger endpoints, and the RSI/Bollinger strategy.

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

Set `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, and `QUANTX_AUTH_SECRET`. Use the Supabase project's **secret** API key, which must remain server-side. Add `TEJHQ_API_KEY` if available. Generate a session secret with:

~~~powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
~~~

Run `database/supabase/001_auth_users.sql` in Supabase SQL Editor before logging in. Then start:

~~~powershell
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
~~~

Swagger: http://127.0.0.1:8001/docs. Authenticate with the demo account seeded by the SQL migration.

## Authentication

`POST /api/v1/auth/login` accepts `{"email":"...","password":"..."}` and reads the account through Supabase's server-only Data API key. The SQL migration stores the demo password as an MD5 hash, as requested. MD5 is not safe for real credentials. Login returns a signed bearer token that expires in 12 hours. `GET /api/v1/auth/me` validates the token. Market, indicator, and strategy routes require it. There is no registration or password reset yet.

Never add `SUPABASE_SECRET_KEY`, TejHQ keys, or `.env` to Git or frontend environment variables. The SQL migration contains an MD5 hash, not the demo plaintext password.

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

## XAMPP MySQL setup

Run `database/legacy-mysql-schema.sql` first, then `database/mysql/002_demo_login.sql`. The second file inserts `demo@quantx.local` with the requested `Test@1234` password stored as an MD5 hash. MD5 is demo-only and unsuitable for real credentials.

This SQL prepares the MySQL database. The current FastAPI login code still reads Supabase PostgreSQL, so the MySQL account is not yet used by the login endpoint.
