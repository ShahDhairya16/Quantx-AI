from __future__ import annotations

from app.market_data import Bar
from app.strategies.common.base import ChartPanel, Column, Row, StrategyService, Table
from app.strategies.rsi import calculator, ranking, report, signals, validator
from app.strategies.rsi.schemas import RsiParams


class RsiStrategy(StrategyService):
    key = "rsi"
    name = "RSI Average"
    description = "Ranks stocks by the average of their 22, 44 and 66-period RSI."
    methodology = (
        "Take the last 70 daily closes of each stock (configurable).",
        "Calculate Wilder RSI over the short, medium and long periods inside that window.",
        "Average RSI = (RSI short + RSI medium + RSI long) / 3.",
        "Rank stocks by Average RSI, highest first.",
    )
    score_label = "Average RSI"
    params_model = RsiParams
    columns = (
        Column("rsi_short", "RSI Short"),
        Column("rsi_medium", "RSI Medium"),
        Column("rsi_long", "RSI Long"),
        Column("average_rsi", "Average RSI"),
    )
    panels = (
        ChartPanel("RSI", lines=("rsi_short", "rsi_medium", "rsi_long"), guides=("bullish_above", "bearish_below")),
    )
    aggregates = ("average_rsi",)
    report_days = 70

    def labels(self, params: RsiParams) -> dict[str, str]:
        return {
            "rsi_short": f"RSI {params.short_period}",
            "rsi_medium": f"RSI {params.medium_period}",
            "rsi_long": f"RSI {params.long_period}",
        }

    def minimum_bars(self, params: RsiParams) -> int:
        return validator.minimum_bars(params)

    def build_rows(self, bars: list[Bar], params: RsiParams, tail: int | None = None) -> list[Row]:
        return signals.apply_signals(calculator.rolling_rows(bars, params, tail), params)

    def report_rows(self, bars: list[Bar], params: RsiParams, days: int) -> list[Row]:
        # The report shows the exact closes behind the score, so its length is the window itself.
        return signals.apply_signals(calculator.window_rows(bars, params), params)

    def wide_table(self, items, params: RsiParams, price_label: str) -> Table:
        return report.closing_price_table(items, self.resolved_columns(params), params, price_label)

    def score(self, row: Row, params: RsiParams) -> float | None:
        return ranking.score(row)
