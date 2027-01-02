from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.strategies.common.base import StrategyParams


class BollingerParams(StrategyParams):
    period: int = Field(default=20, ge=5, le=100, title="SMA period")
    std_dev: float = Field(default=2.0, ge=0.5, le=4, title="Standard deviations")
    confirmation: Literal["reentry", "reentry_rsi", "none"] = Field(default="reentry", title="Confirmation")
    confirm_within: int = Field(default=5, ge=1, le=20, title="Confirm within (sessions)")
    signal_valid_for: int = Field(default=5, ge=1, le=20, title="Signal stays active (sessions)")
    rsi_period: int = Field(default=14, ge=2, le=50, title="RSI period")
    rsi_oversold: float = Field(default=35.0, ge=5, le=50, title="RSI oversold")
    rsi_overbought: float = Field(default=65.0, ge=50, le=95, title="RSI overbought")
