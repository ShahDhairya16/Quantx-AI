# QUANTX AI FastAPI backend

FastAPI application for an educational India-market research simulator. It provides NIFTY universe scans and a deterministic RSI/Bollinger daily strategy. It does not place orders.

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

Set TEJHQ_API_KEY in .env, save, then run:

~~~powershell
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
~~~

Swagger: http://127.0.0.1:8001/docs.

## Strategy API

### Scan the latest setup state across an index

~~~json
{
  "universe": "NIFTY50",
  "start_date": "2026-07-01",
  "end_date": "2026-12-29",
  "settings": {
    "rsi_period": 14,
    "rsi_oversold": 30,
    "rsi_exit": 50,
    "bb_period": 20,
    "bb_std": 2,
    "stop_loss_pct": 5,
    "cost_bps_per_side": 15,
    "slippage_bps_per_side": 5
  }
}
~~~

POST this body to /api/v1/strategy/rsi-bollinger/scan. Set universe to NIFTY50 or NIFTY200.

### Backtest one member

POST to /api/v1/strategy/rsi-bollinger/backtest with universe, symbol, start_date, end_date, optional initial_capital, and the same settings. It verifies the symbol against the current constituent CSV, then returns summary metrics, equity curve, and closed trades.

## Data

- TejHQ supplies daily end-of-day NSE bars. TEJHQ_API_KEY enables split/bonus/dividend-adjusted rows. Keep the key in .env or deployment secrets.
- The current NIFTY 50/200 member lists are read from the public NSE Indices CSVs and cached for 12 hours.
- A cold scan requests one history series per current constituent. The backend limits concurrency and caches each series in memory for six hours.
- Current constituents are not historical point-in-time membership. Older tests therefore have survivorship bias.
- Without TEJHQ_API_KEY, requests fall back to raw OHLCV, which may contain corporate-action jumps.

The strategy assumes a long-only cash-equity simulation. It uses completed close data for signals and next-session open fills, with a configurable stop, cost estimate, and slippage estimate. Those cost defaults are placeholders and need calibration for a chosen broker and order style.

TejHQ publishes the free-key tier for personal use. Since this is a team project and the UI can display provider-derived values, confirm the data-use terms with TejHQ before sharing the live-data demo or redistributing provider data.

The API key is excluded from Git. Do not put it in the frontend or commit it.

