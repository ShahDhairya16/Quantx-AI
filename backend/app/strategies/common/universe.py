"""Index membership: NSE Indices first, then NSElib, then the last list saved in MySQL."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone

from app.db import transaction
from app.market_data import MarketDataError, MarketDataProvider

logger = logging.getLogger(__name__)
NSELIB_TIMEOUT = 25
RETRY_PRIMARY_AFTER = 600


@dataclass(frozen=True)
class Universe:
    name: str
    members: list[dict[str, str]]
    source: str


def _save(universe: Universe) -> None:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with transaction() as cursor:
        cursor.execute("DELETE FROM universe_members WHERE universe = %s", (universe.name,))
        cursor.executemany(
            "INSERT INTO universe_members (universe, symbol, company, source, fetched_at_utc) VALUES (%s, %s, %s, %s, %s)",
            [(universe.name, m["symbol"], m["company"][:160], universe.source, now) for m in universe.members],
        )


def saved_universe(name: str) -> Universe | None:
    with transaction() as cursor:
        cursor.execute(
            "SELECT symbol, company, fetched_at_utc FROM universe_members WHERE universe = %s ORDER BY symbol", (name,)
        )
        rows = cursor.fetchall()
    if not rows:
        return None
    members = [{"symbol": row["symbol"], "company": row["company"]} for row in rows]
    return Universe(name, members, f"Saved list from {rows[0]['fetched_at_utc']:%Y-%m-%d}")


def _from_nselib() -> list[dict[str, str]]:
    from nselib import capital_market

    table = capital_market.nifty50_equity_list()
    members = [
        {"symbol": str(row["Symbol"]).strip().upper(), "company": str(row["Company Name"]).strip()}
        for _, row in table.iterrows()
    ]
    if not members:
        raise ValueError("NSElib returned an empty list")
    return sorted(members, key=lambda item: item["symbol"])


class UniverseService:
    def __init__(self, provider: MarketDataProvider) -> None:
        self.provider = provider
        self._skip_primary_until: dict[str, float] = {}
        self._saved: set[int] = set()

    async def get(self, name: str) -> Universe:
        reason = "the last attempt failed a few minutes ago"
        if self._skip_primary_until.get(name, 0.0) <= time.monotonic():
            try:
                members = await self.provider.universe(name)
                universe = Universe(name, members, "NSE Indices constituent CSV")
                if id(members) not in self._saved:  # the provider returns one cached list for 12 hours
                    await asyncio.to_thread(_save, universe)
                    self._saved.add(id(members))
                return universe
            except MarketDataError as exc:
                reason = str(exc)
                self._skip_primary_until[name] = time.monotonic() + RETRY_PRIMARY_AFTER
            if name == "NIFTY50":  # NSElib has no NIFTY 200 list
                try:
                    members = await asyncio.wait_for(asyncio.to_thread(_from_nselib), NSELIB_TIMEOUT)
                    universe = Universe(name, members, "NSElib")
                    await asyncio.to_thread(_save, universe)
                    return universe
                except Exception as exc:  # NSElib raises many types
                    logger.warning("NSElib could not supply %s: %s", name, exc)
        saved = await asyncio.to_thread(saved_universe, name)
        if saved:
            return saved
        raise MarketDataError(f"The {name} constituent list is unavailable: {reason}")
