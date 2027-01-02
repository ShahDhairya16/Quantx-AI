# QUANTX AI

Educational market-research monorepo: React + Vite frontend and Python + FastAPI backend. It includes a MySQL-backed demo login, India EOD price endpoints, a deterministic RSI/Bollinger strategy, and seven ranking strategies with Excel and CSV reports for current NIFTY 50 and NIFTY 200 constituents.

## Requirements

- Windows PowerShell
- Python 3.11+
- Node.js 20.19+ or 22.12+
- XAMPP MySQL/MariaDB

## First-time setup

### 1. Create the database and demo account

Run these SQL files in order in phpMyAdmin or MySQL:

1. [`database/legacy-mysql-schema.sql`](database/legacy-mysql-schema.sql) creates `quantx_ai` and its tables.
2. [`database/mysql/002_demo_login.sql`](database/mysql/002_demo_login.sql) seeds `demo@quantx.local` with password `Test@1234` stored as an MD5 hash, which the first successful login replaces with scrypt.

3. Strategy tables: after step 2 below, run `python -m app.migrate` from `backend/`. It applies [`database/mysql/003_strategy_platform.sql`](database/mysql/003_strategy_platform.sql) once and is safe to repeat. Importing that file in phpMyAdmin also works.

The demo password is public, so that account is blocked when `QUANTX_ENV=production`. Create real accounts with `python -m app.users you@example.com` from `backend/`. See [`docs/deployment.md`](docs/deployment.md).

### 2. Start FastAPI

~~~powershell
cd D:\QUANTX_AI\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
~~~

The defaults in `.env.example` match a standard local XAMPP install. Set `MYSQL_PASSWORD` if your MySQL root account has a password. Set `QUANTX_AUTH_SECRET` to a random value generated with:

~~~powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
~~~

Add your TejHQ key to `TEJHQ_API_KEY`. Without one, prices are not adjusted for splits and bonuses, so affected stocks are left out of the rankings. Create the strategy tables and start the API:

~~~powershell
python -m app.migrate
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
~~~

### 3. Start React

~~~powershell
cd D:\QUANTX_AI\frontend
npm install
Copy-Item .env.example .env
npm run dev
~~~

Open http://127.0.0.1:5173. FastAPI Swagger is at http://127.0.0.1:8001/docs. Sign in with `demo@quantx.local` and `Test@1234`.

## Authentication

`POST /api/v1/auth/login` checks `quantx_ai.app_users` in MySQL. Passwords are stored with scrypt; an old MD5 hash is upgraded at its next successful login. Five wrong passwords lock that email out for 15 minutes from the same address. Login returns a signed bearer token that expires after 12 hours. `GET /api/v1/auth/me` validates the token. Market, indicator, and strategy routes require that token.

## API endpoints

- `POST /api/v1/auth/login` — validate login and issue token
- `GET /api/v1/auth/me` — validate token and return current user
- `GET /api/v1/market/stocks/{symbol}/latest` — latest available EOD close
- `GET /api/v1/market/stocks/{symbol}/price?date=YYYY-MM-DD` — one stock on one date
- `GET /api/v1/market/universes/{universe}/stocks` — current NIFTY50 or NIFTY200 members
- `GET /api/v1/market/universes/{universe}/prices?date=YYYY-MM-DD` — one daily snapshot filtered to current members
- `GET /api/v1/indicators/rsi/{symbol}` — RSI time series
- `GET /api/v1/indicators/bollinger/{symbol}` — Bollinger Bands time series
- `POST /api/v1/strategy/rsi-bollinger/scan` — scan current constituents
- `POST /api/v1/strategy/rsi-bollinger/backtest` — backtest one symbol

Daily prices are EOD, not live. A date with no trading bar returns 404.

## Strategy platform

RSI Average, Momentum, Bollinger Mean Reversion, ATR Breakout, MACD, EMA Crossover and Donchian Breakout each have their own API under `/api/v1/strategies/{strategy}`, page and report. See [`docs/strategies.md`](docs/strategies.md) for formulas, endpoints, data handling and tests.

## AI vs AI Arena

**Strategy battle** runs the seven strategies on the same past period, stocks, money and costs, with a replay, a published score and a luck check. **AI season** lets AI models (Nemotron and Gemini on free plans, or Claude and OpenAI) paper-trade from today onwards. See [`docs/arena.md`](docs/arena.md).

## Strategy V1

The long-only strategy arms when RSI is oversold and the close is at/below the lower Bollinger Band. It enters after the close recovers above the band and RSI turns up. It exits at the middle band, RSI exit threshold, or a stop. Backtest orders execute at the next session open after a completed daily signal.

Defaults: RSI 14/30/50, Bollinger 20/2, 5% stop, estimated costs 15 bps per side, and estimated slippage 5 bps per side. Current index members are used for scans and symbol eligibility, so historical tests can have survivorship bias. The one-stock backtest is not a multi-stock portfolio simulation. No real orders are placed.

## Database files

`database/legacy-mysql-schema.sql` and `database/mysql/002_demo_login.sql` are the active XAMPP setup, with `database/mysql/003_strategy_platform.sql` for the strategy platform and `database/mysql/004_arena.sql` for the Arena. `database/supabase/001_auth_users.sql` is an older Supabase-only migration and is not used by the current backend.
