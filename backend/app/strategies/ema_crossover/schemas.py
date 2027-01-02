from __future__ import annotations

from pydantic import Field, model_validator

from app.strategies.common.base import StrategyParams


class EmaParams(StrategyParams):
    fast_period: int = Field(default=20, ge=2, le=100, title="Fast EMA")
    slow_period: int = Field(default=50, ge=3, le=200, title="Slow EMA")
    trend_period: int = Field(default=200, ge=10, le=400, title="Trend EMA")

    @model_validator(mode="after")
    def check_periods(self) -> "EmaParams":
        if not self.fast_period < self.slow_period < self.trend_period:
            raise ValueError("EMA periods must increase: fast < slow < trend")
        return self
