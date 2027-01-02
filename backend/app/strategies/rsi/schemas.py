from __future__ import annotations

from pydantic import Field, model_validator

from app.strategies.common.base import StrategyParams


class RsiParams(StrategyParams):
    short_period: int = Field(default=22, ge=2, le=200, title="Short RSI period")
    medium_period: int = Field(default=44, ge=2, le=200, title="Medium RSI period")
    long_period: int = Field(default=66, ge=2, le=200, title="Long RSI period")
    history_days: int = Field(default=70, ge=10, le=260, title="Closing prices used")
    bullish_above: float = Field(default=55.0, ge=50, le=90, title="Bullish above")
    bearish_below: float = Field(default=45.0, ge=10, le=50, title="Bearish below")

    @model_validator(mode="after")
    def check_periods(self) -> "RsiParams":
        if not self.short_period < self.medium_period < self.long_period:
            raise ValueError("RSI periods must increase: short < medium < long")
        if self.history_days <= self.long_period:
            raise ValueError("Closing prices used must be greater than the long RSI period")
        return self
