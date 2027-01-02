from __future__ import annotations

from app.market_data import Bar
from app.strategies.common.base import ChartPanel, Column, Row, StrategyService
from app.strategies.donchian import calculator, ranking, signals, validator
from app.strategies.donchian.schemas import DonchianParams


class DonchianStrategy(StrategyService):
    key = "donchian"
    name = "Donchian Breakout"
    description = "Tracks closes beyond the 20-day price channel, checked against trading volume."
    methodology = (
        "Upper channel = highest high, lower channel = lowest low of the previous 20 sessions, excluding today.",
        "Breakout: close above the upper channel. Breakdown: close below the lower channel.",
        "Volume confirms when it is at least 1.5x its average over the previous 20 sessions (configurable).",
        "Breakout % = distance beyond the broken channel; 0 when price is inside.",
        "Breakout Score = (position in channel - 50) x volume ratio, with the ratio limited to 0.5-2.0.",
    )
    score_label = "Breakout Score"
    params_model = DonchianParams
    columns = (
        Column("upper", "Upper Channel (Highest High)", "price"),
        Column("lower", "Lower Channel (Lowest Low)", "price"),
        Column("channel_position", "Channel Position %", "percent"),
        Column("breakout_percent", "Breakout %", "percent"),
        Column("average_volume", "Average Volume", "integer", in_table=False),
        Column("volume_ratio", "Volume Ratio (x)"),
        Column("volume_confirmation", "Volume Confirmation", "text"),
    )
    price_overlays = ("upper", "lower")
    panels = (
        ChartPanel("Channel position (0 = lower, 100 = upper)", lines=("channel_position",), zero=True),
        ChartPanel("Volume vs average (x)", bars=("volume_ratio",), guides=("volume_multiple",)),
    )
    aggregates = ("channel_position", "volume_ratio")
    report_ohlc = True

    def labels(self, params: DonchianParams) -> dict[str, str]:
        return {
            "upper": f"Upper Channel ({params.upper_period}D High)",
            "lower": f"Lower Channel ({params.lower_period}D Low)",
        }

    def minimum_bars(self, params: DonchianParams) -> int:
        return validator.minimum_bars(params)

    def build_rows(self, bars: list[Bar], params: DonchianParams, tail: int | None = None) -> list[Row]:
        rows = signals.apply_signals(calculator.calculate(bars, params), params)
        return rows if tail is None else rows[-tail:]

    def score(self, row: Row, params: DonchianParams) -> float | None:
        return ranking.score(row)
