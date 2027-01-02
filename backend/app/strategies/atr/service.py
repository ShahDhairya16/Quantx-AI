from __future__ import annotations

from app.market_data import Bar
from app.strategies.atr import calculator, ranking, signals, validator
from app.strategies.atr.schemas import AtrParams
from app.strategies.common.base import ChartPanel, Column, Row, StrategyService


class AtrStrategy(StrategyService):
    key = "atr"
    name = "ATR Volatility Breakout"
    description = "Spots breaks of the 20-day range that come with expanding volatility."
    methodology = (
        "True Range = max(high - low, |high - previous close|, |low - previous close|).",
        "ATR = Wilder's smoothed average of True Range over 14 sessions. ATR % = ATR / close x 100.",
        "Breakout levels are the highest high and lowest low of the previous 20 sessions, excluding today.",
        "A breakout counts only when today's True Range is at least 1.0x the previous ATR (configurable).",
        "Stop-loss = close -/+ 2 ATR. Trailing stop = lookback high - 3 ATR (long) or lookback low + 3 ATR (short).",
        "Breakout Strength = (close - previous high) / ATR. Positive values are above the breakout level.",
    )
    score_label = "Breakout Strength"
    params_model = AtrParams
    columns = (
        Column("previous_close", "Previous Close", "price", in_table=False),
        Column("true_range", "True Range", "price", in_table=False),
        Column("atr", "ATR", "price"),
        Column("atr_percent", "ATR %", "percent"),
        Column("previous_high", "Breakout High", "price"),
        Column("previous_low", "Breakdown Low", "price"),
        Column("expansion", "Volatility Expansion (x)"),
        Column("stop_loss", "Stop-Loss", "price"),
        Column("trailing_stop", "Trailing Stop", "price"),
    )
    price_overlays = ("previous_high", "previous_low", "trailing_stop")
    panels = (
        ChartPanel("ATR (% of price)", lines=("atr_percent",)),
        ChartPanel("Volatility expansion (True Range / previous ATR)", bars=("expansion",), guides=("expansion_multiple",)),
    )
    aggregates = ("atr_percent", "expansion")
    report_ohlc = True

    def labels(self, params: AtrParams) -> dict[str, str]:
        return {"atr": f"ATR {params.atr_period}"}

    def minimum_bars(self, params: AtrParams) -> int:
        return validator.minimum_bars(params)

    def influence_bars(self, params: AtrParams) -> int:
        return validator.influence_bars(params)

    def build_rows(self, bars: list[Bar], params: AtrParams, tail: int | None = None) -> list[Row]:
        rows = signals.apply_signals(calculator.calculate(bars, params), params)
        return rows if tail is None else rows[-tail:]

    def score(self, row: Row, params: AtrParams) -> float | None:
        return ranking.score(row)
