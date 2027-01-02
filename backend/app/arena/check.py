"""Check that each connected AI model answers, using one tiny request per model.

From the backend folder:  python -m app.arena.check
"""

from __future__ import annotations

import asyncio

import httpx

import app  # noqa: F401  (loads backend/.env)
from app.arena.llm import PROVIDERS, ProviderError, ask


async def check() -> dict[str, str]:
    connected = [p for p in PROVIDERS.values() if p.api_key]

    async def one(provider) -> str:
        try:
            answer = await ask(provider, provider.model, "Reply with one word.", "Say ready.", client)
            return f"OK, answered in {answer.latency_ms / 1000:.1f} s"
        except ProviderError as exc:
            return f"PROBLEM: {exc}"

    async with httpx.AsyncClient() as client:
        results = await asyncio.gather(*(one(p) for p in connected))
    return {p.name: result for p, result in zip(connected, results)}


if __name__ == "__main__":
    report = asyncio.run(check())
    for name, result in report.items():
        print(f"{name}: {result}")
    missing = sorted({p.key_variable for p in PROVIDERS.values() if not p.api_key})
    if missing:
        print("Not connected (no key in backend/.env): " + ", ".join(missing))
