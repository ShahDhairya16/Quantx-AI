# Strategy V1 — RSI + Bollinger re-entry

## Chosen interpretation

RSI + Bollinger can be mean-reversion or momentum. V1 is a mean-reversion setup with momentum confirmation: first require an oversold close outside the lower band, then wait for price to recover inside the band while RSI turns up. This avoids entering solely because price is falling. It is long-only.

- Arm: close <= lower band and RSI <= oversold.
- Entry: after an armed setup, close > lower band and RSI > prior RSI.
- Exit: close >= middle band, RSI >= exit threshold, or stop loss.
- Backtest execution: after a signal on a completed daily close, simulate at the next session open. Stop hit checks use daily low; if the session opens below the stop, use the open as the worse fill.

## India market scope

The first version evaluates stocks currently listed in the NIFTY 50 or NIFTY 200. NSE Indices current constituent CSVs provide the symbol list. TejHQ supplies NSE end-of-day bars. Adjusted OHLC is derived from the row adjustment factor, and adjusted close is used directly.

The universe is current membership, not point-in-time membership. Older tests therefore have survivorship bias. TejHQ's index membership endpoint is not part of the free-key tier; use a historical point-in-time constituent source before presenting historical index-level results as unbiased.

The system does not call nsepython for prices. One provider adapter owns TejHQ access, so a different provider can be added without changing indicator logic. Data is daily EOD, not live or intraday.

## API shape

- GET /api/v1/strategy/universes: current NIFTY 50/200 member counts and availability.
- POST /api/v1/strategy/rsi-bollinger/scan: one latest signal snapshot per available constituent.
- POST /api/v1/strategy/rsi-bollinger/backtest: single-symbol trade ledger and summary metrics.

A scan is one request per member on a cold cache. TejHQ free-key quotas apply. The process-local cache is six hours for price series and twelve hours for universe membership.

## Metrics and assumptions

The current backtest reports net P&L, total return, maximum drawdown, trade count, win rate, profit factor, trades, and daily equity curve. Initial capital is applied to one stock at a time; it is not a multi-stock portfolio simulator. Cost and slippage values are estimated configuration inputs, not current broker-specific fees.

## AI boundary

RSI, Bollinger Bands, signals, fills, and performance metrics must remain deterministic and reproducible. A later AI feature can explain a signal or summarize a completed backtest from the stored numeric result. It must not create or modify price data, signal direction, fills, or performance metrics.

One exception, added with the Arena: AI models may choose trades for their own paper portfolios in an AI season. They never touch a strategy's signals, and the backend still does every price, fill and score calculation. See [arena.md](arena.md).
