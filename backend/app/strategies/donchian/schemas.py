from __future__ import annotations

from pydantic import Field

from app.strategies.common.base import StrategyParams


class DonchianParams(StrategyParams):
    upper_period: int = Field(default=20, ge=5, le=250, title="Upper channel (sessions)")
    lower_period: int = Field(default=20, ge=5, le=250, title="Lower channel (sessions)")
    volume_period: int = Field(default=20, ge=5, le=100, title="Average volume (sessions)")
    volume_multiple: float = Field(default=1.5, ge=0, le=10, title="Volume confirmation (x average)")
    require_volume: bool = Field(default=True, title="Require volume confirmation")
