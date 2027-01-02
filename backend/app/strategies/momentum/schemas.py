from __future__ import annotations

from pydantic import Field, model_validator

from app.strategies.common.base import StrategyParams


class MomentumParams(StrategyParams):
    short_months: int = Field(default=6, ge=1, le=23, title="Short lookback (months)")
    long_months: int = Field(default=12, ge=2, le=24, title="Long lookback (months)")
    volatility_months: int = Field(default=12, ge=3, le=24, title="Volatility lookback (months)")
    trading_days_per_year: int = Field(default=252, ge=240, le=260, title="Trading days per year")

    @model_validator(mode="after")
    def check_lookbacks(self) -> "MomentumParams":
        if self.short_months >= self.long_months:
            raise ValueError("The short lookback must be shorter than the long lookback")
        return self
