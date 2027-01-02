# Strategy platform

Seven independent, deterministic strategies that rank NIFTY 50 or NIFTY 200 stocks from daily prices. They are research tools: a high rank is not evidence that a strategy is profitable.

## Architecture

The platform runs on the project's existing stack: React, one FastAPI backend and MySQL/MariaDB. There is no Java service, PostgreSQL or Flyway in this repository. `python -m app.migrate` applies numbered SQL files instead.

| Location | Purpose |
|---|---|
| `backend/app/strategies/<name>/` | One strategy: `schemas` (parameters), `calculator`, `signals`, `ranking`, `validator`, `service` |
| `backend/app/strategies/common/` | Shared prices, universe, calendar, validation, run handling, storage, backtest and reports |
| `backend/app/strategies/registry.py` | The list of strategies |
| `backend/app/strategies/routes.py`, `internal_routes.py` | Public and internal APIs |
| `frontend/src/strategies/` | Dashboard and strategy pages |

To add a strategy, create a module that implements `StrategyService` and add it to the registry. Its API, page, report and the shared tests follow from that.

RSI and Bollinger values reuse `app/strategy/rsi_bollinger.py`. That original strategy and its endpoints are unchanged.

## Strategies (default parameters)

| Key | Score, highest ranks first | Bullish | Bearish |
|---|---|---|---|
| `rsi` | (RSI 22 + RSI 44 + RSI 66) / 3 on the last 70 closes | Above 55 | Below 45 |
| `momentum` | [(6M return / volatility) + (12M return / volatility)] / 2 | Both returns positive | Both negative |
| `bollinger` | Standard deviations below the mean, +1 confirmed buy, -1 confirmed sell | Close back above the lower band within 5 sessions | Close back below the upper band |
| `atr` | (close - previous 20-day high) / ATR 14 | Close above that high with True Range at least 1x the previous ATR | Close below the previous low, same condition |
| `macd` | (MACD line + histogram) / close x 100 | Crossover up, or above signal and zero | Crossover down, or below both |
| `ema` | Mean of EMA 20 vs 50, EMA 50 vs 200 and price vs EMA 200, in % | EMA 20 above 50 and price above 200 | Both below |
| `donchian` | (channel position - 50) x volume ratio limited to 0.5-2 | Close above the previous 20-day high with 1.5x volume | Close below the previous low, same condition |

Choices the original brief left open: the RSI 55/45 levels, and the Bollinger, ATR, MACD, EMA and Donchian score formulas. Thresholds can be changed on each strategy page.

## Public API

Every route needs the login bearer token. `{s}` is a key from the table.

| Route | Purpose |
|---|---|
| `GET /api/v1/strategies` | All strategies with their latest result |
| `GET /api/v1/strategies/{s}` | Overview, settings, headline metrics |
| `POST /api/v1/strategies/{s}/run` | Start a run: `202` while it works, `200` if an identical result is stored |
| `GET /api/v1/strategies/{s}/executions`, `/executions/{id}` | Run history; progress of one run |
| `GET /api/v1/strategies/{s}/rankings` | `page`, `page_size`, `sort`, `order`, `search`, `signal` |
| `GET /api/v1/strategies/{s}/stock/{symbol}` | Prices, indicators and signal history |
| `POST /api/v1/strategies/{s}/backtest` | One stock, with costs and slippage |
| `GET`, `PUT`, `DELETE /api/v1/strategies/{s}/config` | Read, save or reset your parameters |
| `GET /api/v1/strategies/{s}/report?format=xlsx` or `csv` | Download the report |

Internal routes, which store no results, are `POST /internal/v1/strategies/{s}/calculate`, `/signals`, `/rank` and `/backtest`. Request schemas are in Swagger at `/docs`.

Errors: 401 no login, 404 unknown stock, run or no results yet, 409 unfinished run, 422 invalid input or too little history, 502 price provider, 503 database.

## Data

- **Prices**: TejHQ daily bars, downloaded once per stock and stored raw in `market_candles` with an adjustment factor. All strategies read the same rows.
- **Updates**: with a key, recent bars are fetched per stock, and the full history is reloaded if the provider revised its factors. Without a key, one whole-market file per missing day is enough.
- **Corporate actions**: with `TEJHQ_API_KEY`, prices are adjusted. Without it, a stock that opened more than 15% below the previous close is treated as a likely split, bonus or demerger and is not ranked while that affects the result. A genuine crash of that size is left out too.
- **Limits**: about one request every two seconds without a key. The first NIFTY 50 run takes about two minutes and NIFTY 200 about five to seven. Retries follow the provider's `Retry-After`.
- **Universe**: the NSE Indices list, then NSElib (NIFTY 50 only), then the last list saved in MySQL.
- **Calendar**: NSE holidays from NSElib; weekdays only if that is unavailable.

## Known limits

- Rankings use today's index members, so past dates contain survivorship bias.
- Backtests are long only and cover one stock at a time.
- Runs execute inside the API process. Use one worker; a run interrupted by a restart is marked as failed.
- Only runs with default parameters write to `trading_signals`, the table paper trading can use. Nothing places orders.
