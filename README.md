# QUANTX AI

Educational market-research monorepo: React + Vite frontend and Python + FastAPI backend. It includes a Supabase-backed demo login, India EOD price endpoints, and a deterministic RSI/Bollinger strategy for current NIFTY 50 and NIFTY 200 constituents.

## Requirements

- Windows PowerShell
- Python 3.11+
- Node.js 20.19+ or 22.12+
- Supabase project (PostgreSQL Data API enabled)

## First-time setup

### 1. Create the login table and demo account

In the Supabase Dashboard, open **SQL Editor** and run [`database/supabase/001_auth_users.sql`](database/supabase/001_auth_users.sql). The file creates a private-to-the-backend login table and inserts a demo account. It stores an MD5 hash of the demo password, not the plaintext password. MD5 is weak and demo-only.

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

Set `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, and `QUANTX_AUTH_SECRET` in `backend/.env`. Keep the Supabase secret key on the backend only. Generate a session secret with:

~~~powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
~~~

Add your TejHQ key to `TEJHQ_API_KEY` if available, then start the API:

~~~powershell
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
~~~

### 3. Start React

~~~powershell
cd D:\QUANTX_AI\frontend
npm install
Copy-Item .env.example .env
npm run dev
~~~

Open http://127.0.0.1:5173. FastAPI Swagger is at http://127.0.0.1:8001/docs. Use the demo credentials provided with this project. Login returns a signed bearer token that expires after 12 hours. `.env` files are ignored by Git.

## Authentication

`POST /api/v1/auth/login` checks the account in Supabase through the backend's server-only Data API key. The seeded demo password uses MD5 as requested; MD5 is only suitable for this throwaway demo and must be replaced before real accounts are used. `GET /api/v1/auth/me` validates the signed token. Market and strategy routes require that token. There is no user registration or password reset yet.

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

## Strategy V1

The long-only strategy arms when RSI is oversold and the close is at/below the lower Bollinger Band. It enters after the close recovers above the band and RSI turns up. It exits at the middle band, RSI exit threshold, or a stop. Backtest orders execute at the next session open after a completed daily signal.

Defaults: RSI 14/30/50, Bollinger 20/2, 5% stop, estimated costs 15 bps per side, and estimated slippage 5 bps per side. Current index members are used for scans and symbol eligibility, so historical tests can have survivorship bias. The one-stock backtest is not a multi-stock portfolio simulation. No real orders are placed.

## Database

The MySQL schema under `database/legacy-mysql-schema.sql` is retained as a reference. The current login migration is PostgreSQL for Supabase.

## XAMPP MySQL scripts

For the database and demo account in XAMPP, run these scripts in order:

1. `database/legacy-mysql-schema.sql` — creates the `quantx_ai` database and tables.
2. `database/mysql/002_demo_login.sql` — seeds `demo@quantx.local` with password `Test@1234` stored as an MD5 hash.

The MD5 seed is for the college demo only. The current FastAPI login implementation still reads the Supabase PostgreSQL `auth_users` table; these MySQL scripts prepare the MySQL database but do not connect the current API to MySQL.
