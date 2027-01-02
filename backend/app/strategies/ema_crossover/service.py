from __future__ import annotations

from app.market_data import Bar
from app.strategies.common.base import ChartPanel, Column, Row, StrategyService
from app.strategies.ema_crossover import calculator, ranking, signals, validator
from app.strategies.ema_crossover.schemas import EmaParams


class EmaCrossoverStrategy(StrategyService):
    key = "ema"
    name = "EMA Crossover"
    description = "Classifies trends with the 20, 50 and 200-day exponential moving averages."
    methodology = (
        "EMA 20, 50 and 200 of adjusted closes, each seeded with a simple average.",
        "Bullish: EMA 20 above EMA 50 and price above EMA 200. Bearish: both below. Otherwise neutral.",
        "A crossover is the session on which EMA 20 moves to the other side of EMA 50.",
        "Trend Strength = average of (EMA 20 vs EMA 50), (EMA 50 vs EMA 200) and (price vs EMA 200), in %.",
    )
    score_label = "Trend Strength"
    params_model = EmaParams
    columns = (
        Column("ema_fast", "EMA Fast", "price"),
        Column("ema_slow", "EMA Slow", "price"),
        Column("ema_trend", "EMA Trend", "price"),
        Column("fast_slow_gap", "Fast vs Slow %", "percent"),
        Column("slow_trend_gap", "Slow vs Trend %", "percent"),
        Column("price_trend_gap", "Price vs Trend %", "percent"),
        Column("crossover", "Crossover", "text"),
    )
    price_overlays = ("ema_fast", "ema_slow", "ema_trend")
    panels = (ChartPanel("Distance between averages (%)", lines=("fast_slow_gap", "slow_trend_gap"), zero=True),)
    aggregates = ("fast_slow_gap", "price_trend_gap")

    def labels(self, params: EmaParams) -> dict[str, str]:
        return {
            "ema_fast": f"EMA {params.fast_period}",
            "ema_slow": f"EMA {params.slow_period}",
            "ema_trend": f"EMA {params.trend_period}",
            "fast_slow_gap": f"EMA {params.fast_period} vs {params.slow_period} %",
            "slow_trend_gap": f"EMA {params.slow_period} vs {params.trend_period} %",
            "price_trend_gap": f"Price vs EMA {params.trend_period} %",
        }

    def minimum_bars(self, params: EmaParams) -> int:
        return validator.minimum_bars(params)

    def influence_bars(self, params: EmaParams) -> int:
        return validator.influence_bars(params)

    def build_rows(self, bars: list[Bar], params: EmaParams, tail: int | None = None) -> list[Row]:
        rows = signals.apply_signals(calculator.calculate(bars, params))
        return rows if tail is None else rows[-tail:]

    def score(self, row: Row, params: EmaParams) -> float | None:
        return ranking.score(row)
