from __future__ import annotations

from pydantic import Field, model_validator

from app.strategies.common.base import StrategyParams


class MacdParams(StrategyParams):
    fast_period: int = Field(default=12, ge=2, le=100, title="Fast EMA")
    slow_period: int = Field(default=26, ge=3, le=200, title="Slow EMA")
    signal_period: int = Field(default=9, ge=2, le=100, title="Signal EMA")

    @model_validator(mode="after")
    def check_periods(self) -> "MacdParams":
        if self.fast_period >= self.slow_period:
            raise ValueError("The fast EMA must be shorter than the slow EMA")
        return self
