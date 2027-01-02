"""A band breach only arms a setup. A signal needs the configured confirmation."""

from __future__ import annotations

from app.strategies.bollinger.schemas import BollingerParams
from app.strategies.common.base import BEARISH, BULLISH, NEUTRAL, Row, mark


def apply_signals(rows: list[Row], params: BollingerParams) -> list[Row]:
    breach: str | None = None  # side of the last unconfirmed breach
    breach_age = 0
    extreme_rsi = False
    active: str | None = None  # side of the confirmed signal
    active_age = 0
    for row in rows:
        if row["percent_b"] is None:
            continue
        close, rsi = row["close"], row["rsi"]
        side = "low" if close < row["lower"] else "high" if close > row["upper"] else None
        if side:
            if breach != side:
                extreme_rsi = False
            breach, breach_age = side, 0
            if rsi is not None:
                extreme_rsi |= rsi <= params.rsi_oversold if side == "low" else rsi >= params.rsi_overbought
            if active != side or params.confirmation != "none":
                active = None
            if params.confirmation == "none":
                fresh = active is None
                active, active_age = side, 0
                if side == "low":
                    mark(row, BULLISH, "Below lower band: oversold", enter=fresh)
                else:
                    mark(row, BEARISH, "Above upper band: overbought", exit=True)
            elif side == "low":
                mark(row, NEUTRAL, "Below lower band, awaiting confirmation")
            else:
                mark(row, NEUTRAL, "Above upper band, awaiting confirmation", exit=True)
            continue

        reverted = (active == "low" and close >= row["middle"]) or (active == "high" and close <= row["middle"])
        if breach and params.confirmation != "none":
            breach_age += 1
            confirmed = breach_age <= params.confirm_within and (params.confirmation == "reentry" or extreme_rsi)
            if confirmed:
                active, active_age, reverted = breach, 0, False
                breach = None
                if active == "low":
                    mark(row, BULLISH, "Back above lower band: buy confirmed", enter=True)
                else:
                    mark(row, BEARISH, "Back below upper band: sell confirmed", exit=True)
                continue
            breach = None
        if active and not reverted:
            active_age += 1
            if active_age < params.signal_valid_for:
                if active == "low":
                    mark(row, BULLISH, "Reverting up towards the middle band")
                else:
                    mark(row, BEARISH, "Reverting down towards the middle band", exit=True)
                continue
        active = None
        at_mean = close >= row["middle"]
        mark(row, NEUTRAL, "Inside the bands, above the mean" if at_mean else "Inside the bands, below the mean", exit=at_mean)
    return rows
