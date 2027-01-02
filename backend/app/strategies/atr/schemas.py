from __future__ import annotations

from pydantic import Field

from app.strategies.common.base import StrategyParams


class AtrParams(StrategyParams):
    atr_period: int = Field(default=14, ge=2, le=100, title="ATR period")
    breakout_lookback: int = Field(default=20, ge=5, le=250, title="Breakout lookback (sessions)")
    expansion_multiple: float = Field(default=1.0, ge=0, le=5, title="Volatility confirmation (x ATR)")
    stop_multiple: float = Field(default=2.0, ge=0.5, le=10, title="Stop-loss (x ATR)")
    trailing_multiple: float = Field(default=3.0, ge=0.5, le=10, title="Trailing stop (x ATR)")
