"""Ask the AI models for today's decisions in every active season.

Run from the backend folder after closing prices are published, by hand or from Windows Task
Scheduler at about 20:00 IST:  python -m app.arena.daily
"""

from __future__ import annotations

import asyncio
import logging

from app.arena import repository
from app.arena.seasons import SeasonRunner
from app.market_data import MarketDataProvider
from app.strategies.common.runner import StrategyRunner


async def main() -> None:
    runner = SeasonRunner(StrategyRunner(MarketDataProvider()))
    seasons = await asyncio.to_thread(repository.active_seasons)
    if not seasons:
        print("No active AI season.")
    for season in seasons:
        if await asyncio.to_thread(repository.claim_decision_run, season["id"]):
            print(f"Season {season['id']}: {await runner.decide(season)}")
        else:
            print(f"Season {season['id']}: a round is already running.")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
