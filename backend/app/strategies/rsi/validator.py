from __future__ import annotations

from app.strategies.rsi.schemas import RsiParams


def minimum_bars(params: RsiParams) -> int:
    return params.history_days
