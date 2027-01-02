from __future__ import annotations

from app.market_data import Bar
from app.strategies.common.base import ChartPanel, Column, Row, StrategyService
from app.strategies.momentum import calculator, signals, validator
from app.strategies.momentum.schemas import MomentumParams


class MomentumStrategy(StrategyService):
    key = "momentum"
    name = "Momentum"
    description = "Ranks stocks by six and twelve-month returns, adjusted for volatility."
    methodology = (
        "Return = (latest adjusted close / adjusted close N months ago - 1) x 100, for 6 and 12 months.",
        "The base price is the last close on or before the same calendar date N months earlier.",
        "Annualized volatility = sample standard deviation of one year of daily returns x sqrt(252).",
        "Momentum Score = [(6M return / volatility) + (12M return / volatility)] / 2.",
        "Rank stocks by Momentum Score, highest first.",
    )
    score_label = "Momentum Score"
    params_model = MomentumParams
    columns = (
        Column("daily_return", "Daily Return %", "percent", in_table=False),
        Column("return_short", "Short Return %", "percent"),
        Column("return_long", "Long Return %", "percent"),
        Column("volatility", "Annualized Volatility %", "percent"),
        Column("momentum_score", "Momentum Score"),
    )
    panels = (
        ChartPanel("Returns (%)", lines=("return_short", "return_long"), zero=True),
        ChartPanel("Momentum Score", lines=("momentum_score",), zero=True),
    )
    aggregates = ("return_short", "return_long", "volatility")
    report_days = 253

    def labels(self, params: MomentumParams) -> dict[str, str]:
        return {
            "return_short": f"{params.short_months}M Return %",
            "return_long": f"{params.long_months}M Return %",
        }

    def minimum_bars(self, params: MomentumParams) -> int:
        return validator.minimum_bars(params)

    def influence_bars(self, params: MomentumParams) -> int:
        return validator.influence_bars(params)

    def build_rows(self, bars: list[Bar], params: MomentumParams, tail: int | None = None) -> list[Row]:
        return signals.apply_signals(calculator.calculate(bars, params, tail))

    def score(self, row: Row, params: MomentumParams) -> float | None:
        return row["momentum_score"]
