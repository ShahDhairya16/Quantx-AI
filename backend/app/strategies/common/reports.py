"""Excel and CSV reports, rebuilt from the stored prices and parameters of one execution."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.market_data import Bar
from app.strategies.common.base import Row, StockResult, StrategyParams, StrategyService, Table
from app.strategies.common.calendar import IST
from app.strategies.common.runner import evaluate_universe, history_window
from app.strategies.common.validation import clean_bars

XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
CSV_TYPE = "text/csv; charset=utf-8"
NUMBER_FORMATS = {
    "price": "#,##0.00", "percent": "0.00", "number": "0.0000", "integer": "#,##0", "text": "@", "date": "yyyy-mm-dd",
}
DISCLAIMER = (
    "Educational research only. A technical ranking is not evidence of a profitable strategy and not investment advice."
)
HEADER_FILL = PatternFill("solid", fgColor="14323A")
HEADER_FONT = Font(bold=True, color="FFFFFF")
TITLE_FONT = Font(bold=True, size=16, color="14323A")
SECTION_FONT = Font(bold=True, size=12, color="14323A")
SIGNAL_FONTS = {"BULLISH": Font(color="1B7F5C", bold=True), "BEARISH": Font(color="B3363E", bold=True)}


@dataclass
class ReportData:
    strategy: StrategyService
    params: StrategyParams
    execution: dict[str, Any]
    items: list[tuple[StockResult, list[Row]]]  # ranked, with each stock's historical rows
    errors: list[dict[str, str]]
    generated_at: datetime

    @property
    def price_label(self) -> str:
        return "Adjusted Close" if self.execution["adjusted_prices"] else "Close (Unadjusted)"


def collect(
    strategy: StrategyService, params: StrategyParams, execution: dict[str, Any], members: list[dict[str, str]],
    instruments: dict[str, int], series: dict[int, list[Bar]], days: int,
) -> ReportData:
    """Repeat the execution's calculation from stored prices and keep the history behind it."""
    market_date = execution["market_data_date"]
    ranked, errors = evaluate_universe(strategy, params, members, instruments, series, market_date, {})
    start = history_window(market_date)
    items = []
    for result in ranked:
        bars = [bar for bar in series[instruments[result.symbol]] if start <= bar.date <= market_date]
        items.append((result, strategy.report_rows(clean_bars(bars).bars, params, days)))
    return ReportData(
        strategy, params, execution, items, execution["error_details"]["stocks"] + errors, datetime.now(timezone.utc)
    )


def file_name(data: ReportData, extension: str) -> str:
    return f"quantx_{data.strategy.key}_{data.execution['universe'].lower()}_{data.execution['market_data_date']}.{extension}"


# ---------- tables ----------

def ranking_table(data: ReportData) -> Table:
    columns = data.strategy.resolved_columns(data.params)
    has_score = any(column.label == data.strategy.score_label for column in columns)
    header = [("Rank", "integer"), ("Symbol", "text"), ("Company", "text"), ("Date", "date"), (data.price_label, "price")]
    header += [(c.label, c.kind) for c in columns]
    if not has_score:
        header.append((data.strategy.score_label, "number"))
    header += [("Direction", "text"), ("Signal", "text"), ("Data Notes", "text")]
    rows = []
    for position, (result, _) in enumerate(data.items, start=1):
        row = [position, result.symbol, result.company, result.row["date"], result.row["close"]]
        row += [result.row[c.key] for c in columns]
        if not has_score:
            row.append(result.score)
        rows.append([*row, result.row["direction"], result.row["label"], "; ".join(result.warnings)])
    return Table("Rankings", header, rows)


def history_table(data: ReportData) -> Table:
    columns = data.strategy.resolved_columns(data.params)
    header = [("Final Rank", "integer"), ("Symbol", "text"), ("Company", "text"), ("Date", "date")]
    prices = ["close"]
    if data.strategy.report_ohlc:
        header += [("Open", "price"), ("High", "price"), ("Low", "price")]
        prices = ["open", "high", "low", "close"]
    header.append((data.price_label, "price"))
    if data.strategy.report_ohlc:
        header.append(("Volume", "integer"))
        prices.append("volume")
    header += [(c.label, c.kind) for c in columns] + [("Direction", "text"), ("Signal", "text")]
    rows = [
        [position, result.symbol, result.company, row["date"], *(row[key] for key in prices),
         *(row[c.key] for c in columns), row["direction"], row["label"]]
        for position, (result, history) in enumerate(data.items, start=1)
        for row in history
    ]
    return Table("Historical Data", header, rows)


# ---------- CSV ----------

def _csv_value(value: Any, kind: str) -> Any:
    if value is None:
        return ""
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, float):
        return f"{value:.{4 if kind in {'price', 'percent'} else 6}f}"
    text = str(value)
    # Spreadsheets run text that starts with these characters as a formula.
    return "'" + text if isinstance(value, str) and text[:1] in "=+-@\t\r" and text else text


def to_csv(data: ReportData) -> bytes:
    table = data.strategy.wide_table(data.items, data.params, data.price_label) or history_table(data)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([label for label, _ in table.columns] + ["Market Data Date", "Generated At (UTC)"])
    tail = [data.execution["market_data_date"].isoformat(), data.generated_at.strftime("%Y-%m-%dT%H:%M:%SZ")]
    kinds = [kind for _, kind in table.columns]
    for row in table.rows:
        writer.writerow([_csv_value(value, kind) for value, kind in zip(row, kinds)] + tail)
    return buffer.getvalue().encode("utf-8-sig")  # the BOM makes Excel read it as UTF-8


# ---------- Excel ----------

def _add_table(book: Workbook, table: Table, freeze_columns: int) -> None:
    sheet = book.create_sheet(table.title)
    sheet.freeze_panes = f"{get_column_letter(freeze_columns + 1)}2"
    sheet.row_dimensions[1].height = 34
    for index, (label, _) in enumerate(table.columns, start=1):
        width = 30 if label in {"Company", "Signal"} else 40 if label == "Data Notes" else max(12, min(20, len(label) + 2))
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(table.columns))}{len(table.rows) + 1}"
    header = []
    for label, _ in table.columns:
        cell = WriteOnlyCell(sheet, value=label)
        cell.font, cell.fill = HEADER_FONT, HEADER_FILL
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        header.append(cell)
    sheet.append(header)
    formats = [NUMBER_FORMATS[kind] for _, kind in table.columns]
    for row in table.rows:
        cells = []
        for value, number_format in zip(row, formats):
            cell = WriteOnlyCell(sheet, value=value)
            if isinstance(value, str):
                cell.data_type = "s"  # never a formula
                if value in SIGNAL_FONTS:
                    cell.font = SIGNAL_FONTS[value]
            elif value is not None:
                cell.number_format = number_format
            cells.append(cell)
        sheet.append(cells)


def _text_sheet(book: Workbook, title: str, lines: list[tuple[Any, ...]], widths: tuple[int, ...]) -> None:
    """Simple sheet; a one-item tuple is a section heading and the first line is the title."""
    sheet = book.create_sheet(title)
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    for number, line in enumerate(lines):
        cells = []
        for position, value in enumerate(line):
            cell = WriteOnlyCell(sheet, value=value)
            cell.alignment = Alignment(wrap_text=number > 0 and len(line) > 1, vertical="top", horizontal="left")
            if isinstance(value, str):
                cell.data_type = "s"
            elif isinstance(value, float):
                cell.number_format = "0.0000"
            elif isinstance(value, date):
                cell.number_format = NUMBER_FORMATS["date"]
            if number == 0:
                cell.font = TITLE_FONT
            elif len(line) == 1:
                cell.font = SECTION_FONT
            elif position == 0:
                cell.font = Font(bold=True)
            cells.append(cell)
        sheet.append(cells)


def _summary_lines(data: ReportData) -> list[tuple[Any, ...]]:
    run, strategy = data.execution, data.strategy
    count = lambda name: sum(1 for result, _ in data.items if result.row["direction"] == name)  # noqa: E731
    lines: list[tuple[Any, ...]] = [
        (f"QUANTX AI - {strategy.name} Report",),
        ("Universe", run["universe"]),
        ("Constituent list", run["universe_source"] or ""),
        ("Market data date", run["market_data_date"]),
        ("Report generated", data.generated_at.astimezone(IST).strftime("%Y-%m-%d %H:%M IST")),
        ("Execution ID", run["execution_uid"]),
        ("Prices", "TejHQ daily, adjusted for corporate actions" if run["adjusted_prices"]
         else "TejHQ daily, NOT adjusted. Stocks with a likely split or bonus are left out of the ranking"),
        ("Stocks ranked", len(data.items)),
        ("Stocks not ranked", len(data.errors)),
        ("Bullish", count("BULLISH")),
        ("Bearish", count("BEARISH")),
        ("Neutral", count("NEUTRAL")),
        (f"Top 10 by {strategy.score_label}",),
    ]
    lines += [(f"{n}. {r.symbol}", r.score, r.row["label"]) for n, (r, _) in enumerate(data.items[:10], start=1)]
    lines += [
        ("Notes",),
        ("Disclaimer", DISCLAIMER),
        ("Survivorship", "The universe is today's index membership, so past dates can contain survivorship bias."),
    ]
    return lines


def _methodology_lines(data: ReportData) -> list[tuple[Any, ...]]:
    lines: list[tuple[Any, ...]] = [(f"{data.strategy.name} - Methodology",)]
    lines += [(f"Step {n}", text) for n, text in enumerate(data.strategy.methodology, start=1)]
    lines.append(("Parameters used in this report",))
    fields = type(data.params).model_fields
    for name, value in data.params.model_dump().items():
        lines.append((fields[name].title or name, ("Yes" if value else "No") if isinstance(value, bool) else value))
    return lines


def to_xlsx(data: ReportData) -> bytes:
    book = Workbook(write_only=True)
    _text_sheet(book, "Summary", _summary_lines(data), (30, 42, 48))
    _add_table(book, ranking_table(data), freeze_columns=3)
    wide = data.strategy.wide_table(data.items, data.params, data.price_label)
    if wide:
        _add_table(book, wide, freeze_columns=3)
    _add_table(book, history_table(data), freeze_columns=4)
    _text_sheet(book, "Methodology", _methodology_lines(data), (34, 100))
    _add_table(
        book,
        Table("Not Ranked", [("Symbol", "text"), ("Data Notes", "text")], [[e["symbol"], e["error"]] for e in data.errors]),
        freeze_columns=1,
    )
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()
