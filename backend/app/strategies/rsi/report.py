"""The RSI report layout: one row per stock with every closing price from D-69 to D0."""

from __future__ import annotations

from collections import Counter

from app.strategies.common.base import Column, Row, StockResult, Table
from app.strategies.rsi.schemas import RsiParams


def closing_price_table(
    items: list[tuple[StockResult, list[Row]]], columns: list[Column], params: RsiParams, price_label: str
) -> Table:
    days = params.history_days
    # Stocks normally share the same sessions. The header shows the common date, and a stock that
    # missed a session (e.g. a trading halt) is flagged because its columns hold earlier dates.
    common = [Counter(rows[i]["date"] for _, rows in items).most_common(1)[0][0] for i in range(days)] if items else []
    header = [("Rank", "integer"), ("Symbol", "text"), ("Company", "text")]
    for i, day in enumerate(common):
        offset = days - 1 - i
        header.append((f"{price_label} {f'D-{offset}' if offset else 'D0'} ({day.isoformat()})", "price"))
    header += [(column.label, column.kind) for column in columns]
    header += [("Signal", "text"), ("Dates Match Header", "text")]
    table_rows = []
    for position, (result, rows) in enumerate(items, start=1):
        aligned = all(row["date"] == day for row, day in zip(rows, common))
        table_rows.append(
            [position, result.symbol, result.company, *(row["close"] for row in rows),
             *(result.row[column.key] for column in columns), result.row["label"],
             "Yes" if aligned else "No - see Historical Data"]
        )
    return Table("Closing Prices", header, table_rows)
