from __future__ import annotations

from app.strategies.common.base import BEARISH, BULLISH, NEUTRAL, Row, mark
from app.strategies.donchian.schemas import DonchianParams


def apply_signals(rows: list[Row], params: DonchianParams) -> list[Row]:
    for row in rows:
        if row["breakout_percent"] is None:
            continue
        ratio = row["volume_ratio"]
        if ratio is not None:
            row["volume_confirmation"] = "Confirmed" if ratio >= params.volume_multiple else "Not confirmed"
        # Missing volume cannot veto a breakout; the label still says it was unavailable.
        accepted = not params.require_volume or row["volume_confirmation"] != "Not confirmed"
        suffix = ", volume unavailable" if ratio is None else ""
        if row["breakout_percent"] > 0:
            if accepted:
                mark(row, BULLISH, "Breakout above the upper channel" + suffix, enter=True)
            else:
                mark(row, NEUTRAL, "Above the upper channel, volume not confirmed")
        elif row["breakout_percent"] < 0:
            # Leaving a long position does not wait for volume.
            if accepted:
                mark(row, BEARISH, "Breakdown below the lower channel" + suffix, exit=True)
            else:
                mark(row, NEUTRAL, "Below the lower channel, volume not confirmed", exit=True)
        else:
            mark(row, NEUTRAL, "No breakout")
    return rows
