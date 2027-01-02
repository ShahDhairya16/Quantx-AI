from __future__ import annotations

from app.market_data import Bar
from app.strategies.common.base import ChartPanel, Column, Row, StrategyService
from app.strategies.macd import calculator, ranking, signals, validator
from app.strategies.macd.schemas import MacdParams


class MacdStrategy(StrategyService):
    key = "macd"
    name = "MACD Trend"
    description = "Follows trend changes using the MACD line, its signal line and the histogram."
    methodology = (
        "MACD line = EMA 12 - EMA 26 of adjusted closes. Each EMA is seeded with a simple average.",
        "Signal line = EMA 9 of the MACD line. Histogram = MACD line - signal line.",
        "A crossover is the session on which the histogram changes sign.",
        "Momentum is positive above both the signal line and zero, and negative below both.",
        "MACD Strength = (MACD line + histogram) / close x 100, so prices of any size compare fairly.",
    )
    score_label = "MACD Strength"
    params_model = MacdParams
    columns = (
        Column("ema_fast", "EMA Fast", "price"),
        Column("ema_slow", "EMA Slow", "price"),
        Column("macd", "MACD Line"),
        Column("signal_line", "Signal Line"),
        Column("histogram", "Histogram"),
    )
    price_overlays = ("ema_fast", "ema_slow")
    panels = (ChartPanel("MACD", lines=("macd", "signal_line"), bars=("histogram",), zero=True),)

    def labels(self, params: MacdParams) -> dict[str, str]:
        return {"ema_fast": f"EMA {params.fast_period}", "ema_slow": f"EMA {params.slow_period}"}

    def minimum_bars(self, params: MacdParams) -> int:
        return validator.minimum_bars(params)

    def influence_bars(self, params: MacdParams) -> int:
        return validator.influence_bars(params)

    def build_rows(self, bars: list[Bar], params: MacdParams, tail: int | None = None) -> list[Row]:
        rows = signals.apply_signals(calculator.calculate(bars, params))
        return rows if tail is None else rows[-tail:]

    def score(self, row: Row, params: MacdParams) -> float | None:
        return ranking.score(row)
