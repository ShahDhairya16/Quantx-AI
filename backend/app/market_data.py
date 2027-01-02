from __future__ import annotations

import asyncio
import csv
import io
import os
import time
from dataclasses import dataclass
from datetime import date
from typing import Any

import httpx


class MarketDataError(RuntimeError):
    """A market-data request failed or returned an unusable payload."""

    retryable = False
    retry_after: float | None = None


class TransientMarketDataError(MarketDataError):
    """A failure worth retrying: rate limit, timeout or provider-side 5xx."""

    retryable = True

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


def _retry_after(response: httpx.Response) -> float | None:
    try:
        return max(0.0, min(120.0, float(response.headers["retry-after"])))
    except (KeyError, ValueError):
        return None


@dataclass(frozen=True)
class Bar:
    date: date
    open: float
    high: float
    low: float
    close: float
    volume: int
    raw_close: float
    adjusted: bool


INDEX_CSV_URLS = {
    "NIFTY50": "https://www.niftyindices.com/IndexConstituent/ind_nifty50list.csv",
    "NIFTY200": "https://www.niftyindices.com/IndexConstituent/ind_nifty200list.csv",
}


class MarketDataProvider:
    """TejHQ daily bars plus current NSE Indices constituent lists."""

    def __init__(self) -> None:
        self.base_url = os.getenv("TEJHQ_BASE_URL", "https://api.tejhq.dev").rstrip("/")
        self.api_key = os.getenv("TEJHQ_API_KEY", "").strip()
        self._prices: dict[tuple[str, date, date, bool], tuple[float, list[Bar]]] = {}
        self._universes: dict[str, tuple[float, list[dict[str, str]]]] = {}
        self._lock = asyncio.Lock()

    @property
    def uses_adjusted_prices(self) -> bool:
        return bool(self.api_key)

    async def universe(self, name: str) -> list[dict[str, str]]:
        key = name.upper().replace(" ", "")
        if key not in INDEX_CSV_URLS:
            raise MarketDataError("Supported universes are NIFTY50 and NIFTY200.")
        cached = self._universes.get(key)
        if cached and cached[0] > time.monotonic():
            return cached[1]

        headers = {
            "User-Agent": "QUANTX-AI-college-project/0.1",
            "Referer": "https://www.niftyindices.com/",
        }
        try:
            async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers=headers) as client:
                response = await client.get(INDEX_CSV_URLS[key])
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise MarketDataError(
                f"Could not load the current {key} constituent list from NSE Indices: {exc}"
            ) from exc

        reader = csv.DictReader(io.StringIO(response.content.decode("utf-8-sig")))
        members: list[dict[str, str]] = []
        for raw in reader:
            row = {str(k or "").strip().casefold(): str(v or "").strip() for k, v in raw.items()}
            symbol = row.get("symbol", "").upper()
            series = row.get("series", "EQ").upper()
            company = row.get("company name", row.get("company_name", symbol))
            if symbol and series in {"EQ", ""}:
                members.append({"symbol": symbol, "company": company})
        if not members:
            raise MarketDataError(
                f"NSE Indices returned no {key} symbols. Check the constituent CSV format or availability."
            )
        members.sort(key=lambda item: item["symbol"])
        async with self._lock:
            self._universes[key] = (time.monotonic() + 12 * 60 * 60, members)
        return members

    async def daily_bars(self, symbol: str, start: date, end: date, *, use_cache: bool = True) -> list[Bar]:
        adjusted = self.uses_adjusted_prices
        cache_key = (symbol.upper(), start, end, adjusted)
        cached = self._prices.get(cache_key) if use_cache else None
        if cached and cached[0] > time.monotonic():
            return cached[1]

        endpoint = "adjusted" if adjusted else "ohlcv"
        url = f"{self.base_url}/v1/{endpoint}/nse/{symbol.upper()}"
        headers = {"Authorization": f"Bearer {self.api_key}"} if adjusted else {}
        try:
            async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
                response = await client.get(
                    url,
                    params={"from": start.isoformat(), "to": end.isoformat()},
                    headers=headers,
                )
            if response.status_code == 401 and adjusted:
                raise MarketDataError("TejHQ rejected the API key. Check TEJHQ_API_KEY in backend/.env.")
            if response.status_code == 402:
                raise MarketDataError("TejHQ says this endpoint is not enabled for the current key plan.")
            if response.status_code == 429:
                raise TransientMarketDataError(
                    "TejHQ rate limit reached. Wait before running another universe scan.",
                    _retry_after(response),
                )
            if response.status_code >= 500:
                raise TransientMarketDataError(f"TejHQ is temporarily unavailable (HTTP {response.status_code}).")
            response.raise_for_status()
            payload: Any = response.json()
        except MarketDataError:
            raise
        except httpx.TransportError as exc:
            raise TransientMarketDataError(f"TejHQ could not be reached for {symbol}: {exc}") from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise MarketDataError(f"TejHQ request failed for {symbol}: {exc}") from exc

        rows = payload.get("data", []) if isinstance(payload, dict) else payload
        bars: list[Bar] = []
        for row in rows:
            try:
                raw_close = float(row["close"])
                factor = float(row.get("adj_factor_cumulative") or 1.0)
                adj_close = row.get("adj_close")
                if adjusted and adj_close is not None and raw_close:
                    factor = float(adj_close) / raw_close
                bars.append(
                    Bar(
                        date=date.fromisoformat(str(row["date"])[:10]),
                        open=float(row["open"]) * factor,
                        high=float(row["high"]) * factor,
                        low=float(row["low"]) * factor,
                        close=float(adj_close) if adjusted and adj_close is not None else raw_close * factor,
                        volume=int(float(row.get("volume") or 0)),
                        raw_close=raw_close,
                        adjusted=adjusted,
                    )
                )
            except (KeyError, TypeError, ValueError):
                continue
        bars.sort(key=lambda bar: bar.date)
        if not use_cache:
            return bars
        async with self._lock:
            self._prices[cache_key] = (time.monotonic() + 6 * 60 * 60, bars)
        return bars

    async def snapshot(self, trading_date: date) -> list[dict[str, Any]]:
        url = f"{self.base_url}/v1/snapshot/nse"
        try:
            async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
                response = await client.get(url, params={"date": trading_date.isoformat()})
            if response.status_code == 429:
                raise TransientMarketDataError("TejHQ rate limit reached.", _retry_after(response))
            response.raise_for_status()
            payload: Any = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise MarketDataError(f"TejHQ snapshot request failed for {trading_date}: {exc}") from exc
        rows = payload.get("data", []) if isinstance(payload, dict) else payload
        if not isinstance(rows, list):
            raise MarketDataError("TejHQ returned an unexpected snapshot response.")
        return [row for row in rows if isinstance(row, dict)]