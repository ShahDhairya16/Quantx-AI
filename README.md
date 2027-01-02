# QUANTX AI

Educational market-research monorepo: React + Vite frontend and Python + FastAPI backend. Current implementation includes a deterministic RSI/Bollinger daily strategy for current NIFTY 50 and NIFTY 200 constituents.

## Requirements

- Windows PowerShell
- Python 3.11+
- Node.js 20.19+ or 22.12+

## First-time local setup

Copy the backend environment template and add your own TejHQ key. Never paste the key into source code or commit .env.

### Terminal 1 — FastAPI

~~~powershell
cd D:\QUANTX_AI\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
~~~

In .env, set TEJHQ_API_KEY to your key, save it, then start the API:

~~~powershell
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
~~~

If you already have .venv, activate it and run python -m pip install -r requirements.txt after dependencies change.

### Terminal 2 — React

~~~powershell
cd D:\QUANTX_AI\frontend
npm install
Copy-Item .env.example .env
npm run dev
~~~

Open http://127.0.0.1:5173. FastAPI Swagger is at http://127.0.0.1:8001/docs. Leave both terminals open.

## Strategy V1

The first strategy is long-only and uses daily end-of-day bars:

1. Arm a setup after RSI is at or below the oversold threshold and the close is at or below the lower Bollinger Band.
2. Confirm entry only when the close recovers above the lower band and RSI rises versus the previous close.
3. Exit when the close reaches the middle Bollinger Band, RSI reaches its exit threshold, or the stop is hit.
4. In the backtest, signals use completed daily bars and entries/exits execute at the next session open. Stops are checked against the session low; a gap through the stop fills at the open.

Defaults: RSI 14, oversold 30, RSI exit 50, Bollinger 20/2, stop 5%, estimated cost 15 bps/side, estimated slippage 5 bps/side. Costs are assumptions, not a broker contract.

The Strategy Lab scans current NIFTY 50 or NIFTY 200 constituents and backtests one selected stock. A scan makes one TejHQ history request per constituent on a cold cache; responses are cached in process for six hours. The free TejHQ key quota is finite. TejHQ index membership history is a paid API endpoint, so current-member scans and single-stock eligibility checks can have survivorship bias. The current index list comes from NSE Indices.

TejHQ returns daily end-of-day data, not intraday prices. Its free key enables adjusted history; without a key, this app falls back to raw daily OHLCV. Set TEJHQ_API_KEY to use adjusted prices.

Indicator and backtest math is deterministic. AI should later help explain results or compare runs; it must not alter numeric signals or invent market data. No real trades are placed.

## API endpoints

- GET /api/v1/health
- GET /api/v1/strategy/universes
- POST /api/v1/strategy/rsi-bollinger/scan
- POST /api/v1/strategy/rsi-bollinger/backtest
- GET /docs — interactive Swagger UI

See backend/README.md and docs/strategy_v1.md for details.

## Database

The MySQL schema under database/ is retained as a reference. Supabase uses PostgreSQL and is not connected yet.
