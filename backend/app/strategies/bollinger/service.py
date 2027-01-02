from __future__ import annotations

from app.market_data import Bar
from app.strategies.bollinger import calculator, ranking, signals, validator
from app.strategies.bollinger.schemas import BollingerParams
from app.strategies.common.base import ChartPanel, Column, Row, StrategyService


class BollingerStrategy(StrategyService):
    key = "bollinger"
    name = "Bollinger Mean Reversion"
    description = "Finds stocks stretched away from their 20-day mean and waits for price to turn back."
    methodology = (
        "Middle band = 20-day SMA of adjusted closes. Upper and lower bands = SMA +/- 2 standard deviations.",
        "%B = (close - lower) / (upper - lower) x 100. Bandwidth = (upper - lower) / middle x 100.",
        "A close outside a band only arms a setup; it is not a signal by itself.",
        "The signal is confirmed when price closes back inside the bands (optionally also requiring an extreme RSI).",
        "Reversion Score = standard deviations below the mean, +1 for a confirmed buy, -1 for a confirmed sell.",
    )
    score_label = "Reversion Score"
    params_model = BollingerParams
    columns = (
        Column("middle", "SMA (Middle Band)", "price"),
        Column("std", "Standard Deviation", "price", in_table=False),
        Column("upper", "Upper Band", "price"),
        Column("lower", "Lower Band", "price"),
        Column("percent_b", "%B", "percent"),
        Column("bandwidth", "Bandwidth %", "percent"),
        Column("to_lower", "Above Lower Band %", "percent"),
        Column("to_upper", "Below Upper Band %", "percent"),
        Column("rsi", "RSI", in_table=False),
    )
    price_overlays = ("upper", "middle", "lower")
    panels = (
        ChartPanel("%B (0 = lower band, 100 = upper band)", lines=("percent_b",), zero=True),
        ChartPanel("Bandwidth (%)", lines=("bandwidth",)),
    )
    aggregates = ("percent_b", "bandwidth")

    def labels(self, params: BollingerParams) -> dict[str, str]:
        return {"middle": f"SMA {params.period} (Middle)", "rsi": f"RSI {params.rsi_period}"}

    def minimum_bars(self, params: BollingerParams) -> int:
        return validator.minimum_bars(params)

    def build_rows(self, bars: list[Bar], params: BollingerParams, tail: int | None = None) -> list[Row]:
        rows = signals.apply_signals(calculator.calculate(bars, params), params)
        return rows if tail is None else rows[-tail:]

    def score(self, row: Row, params: BollingerParams) -> float | None:
        return ranking.score(row)
