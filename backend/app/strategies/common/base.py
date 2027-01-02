"""The contract every strategy module implements, and the evaluation all of them share."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any, ClassVar, Literal

from pydantic import BaseModel, ConfigDict

from app.market_data import Bar
from app.strategies.common.validation import InsufficientDataError, check_usable, clean_bars

Direction = Literal["BULLISH", "BEARISH", "NEUTRAL"]
BULLISH: Direction = "BULLISH"
BEARISH: Direction = "BEARISH"
NEUTRAL: Direction = "NEUTRAL"
Row = dict[str, Any]


class StrategyParams(BaseModel):
    """Base for strategy parameters: unknown names and NaN/inf are rejected."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


@dataclass(frozen=True)
class Column:
    """How one calculated value is labelled and formatted in the API, tables, charts and reports."""

    key: str
    label: str
    kind: Literal["price", "percent", "number", "text", "integer", "flag"] = "number"
    in_table: bool = True


@dataclass(frozen=True)
class ChartPanel:
    """One indicator chart. Series sharing a panel share one y-axis, so they share a unit."""

    title: str
    lines: tuple[str, ...] = ()
    bars: tuple[str, ...] = ()
    guides: tuple[str, ...] = ()  # parameter names drawn as horizontal reference lines
    zero: bool = False


@dataclass
class Table:
    """A report table: (header, number kind) per column, plus the rows."""

    title: str
    columns: list[tuple[str, str]]
    rows: list[list[Any]]


@dataclass
class StockResult:
    symbol: str
    company: str
    row: Row
    score: float
    warnings: list[str] = field(default_factory=list)


class StrategyService(ABC):
    key: ClassVar[str]
    name: ClassVar[str]
    description: ClassVar[str]
    methodology: ClassVar[tuple[str, ...]]
    score_label: ClassVar[str]
    params_model: ClassVar[type[StrategyParams]]
    columns: ClassVar[tuple[Column, ...]]
    price_overlays: ClassVar[tuple[str, ...]] = ()
    panels: ClassVar[tuple[ChartPanel, ...]]
    # Columns averaged across the universe for the page's headline metrics.
    aggregates: ClassVar[tuple[str, ...]] = ()
    report_days: ClassVar[int] = 120
    report_ohlc: ClassVar[bool] = False

    @abstractmethod
    def minimum_bars(self, params: Any) -> int:
        """Bars needed before the latest bar can be calculated."""

    def influence_bars(self, params: Any) -> int:
        """Bars that still affect the latest value; an unadjusted split in them would corrupt it."""
        return self.minimum_bars(params)

    @abstractmethod
    def build_rows(self, bars: list[Bar], params: Any, tail: int | None = None) -> list[Row]:
        """Calculated values plus signal fields for the last `tail` bars (all bars when None).

        Each row has date, open, high, low, close, volume, the strategy's columns, and
        direction, label, enter and exit. Row i may use bars 0..i only.
        """

    @abstractmethod
    def score(self, row: Row, params: Any) -> float | None:
        """Ranking score for one row; higher ranks first. None when not calculable."""

    def labels(self, params: Any) -> dict[str, str]:
        """Column labels that depend on the parameters, such as "RSI 22"."""
        return {}

    def resolved_columns(self, params: Any) -> list[Column]:
        labels = self.labels(params)
        return [replace(column, label=labels.get(column.key, column.label)) for column in self.columns]

    def report_rows(self, bars: list[Bar], params: Any, days: int) -> list[Row]:
        return self.build_rows(bars, params, tail=days)

    def wide_table(self, items: list[tuple[StockResult, list[Row]]], params: Any, price_label: str) -> Table | None:
        """Optional strategy-specific sheet with one row per stock; it is also the CSV layout."""
        return None

    def evaluate(self, symbol: str, company: str, bars: list[Bar], params: Any, market_date: date) -> StockResult:
        """Latest values for one stock. Raises InsufficientDataError when it cannot be ranked."""
        cleaned = clean_bars(bars, market_date)
        check_usable(cleaned.bars, self.minimum_bars(params), market_date, self.influence_bars(params))
        row = self.build_rows(cleaned.bars, params, tail=1)[-1]
        score = self.score(row, params)
        if score is None:
            raise InsufficientDataError("The score is undefined because prices did not move enough to measure it")
        return StockResult(symbol, company, row, score, cleaned.warnings)


def base_row(bar: Bar) -> Row:
    return {
        "date": bar.date, "open": bar.open, "high": bar.high, "low": bar.low,
        "close": bar.close, "volume": bar.volume,
        "direction": NEUTRAL, "label": "Warming up", "enter": False, "exit": False,
    }


def mark(row: Row, direction: Direction, label: str, *, enter: bool = False, exit: bool = False) -> None:
    row.update(direction=direction, label=label, enter=enter, exit=exit)


def rank(results: list[StockResult]) -> list[StockResult]:
    """Highest score first; ties break alphabetically so a ranking is reproducible."""
    return sorted(results, key=lambda item: (-item.score, item.symbol))


def signal_history(rows: list[Row]) -> list[Row]:
    """Rows where the signal changed, newest first."""
    changes = [
        current for previous, current in zip(rows, rows[1:])
        if (previous["direction"], previous["label"]) != (current["direction"], current["label"])
    ]
    return changes[::-1]
