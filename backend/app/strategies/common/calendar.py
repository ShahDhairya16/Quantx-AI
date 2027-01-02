"""NSE session helpers. Holidays come from NSElib; without it, only weekends are excluded."""

from __future__ import annotations

import logging
import time
from datetime import date, datetime, timedelta, timezone

logger = logging.getLogger(__name__)
IST = timezone(timedelta(hours=5, minutes=30))
# End-of-day files are published in the evening; before this the previous session is the latest.
EOD_PUBLISH_HOUR = 19

_holidays: tuple[float, frozenset[date]] | None = None


def nse_holidays() -> frozenset[date]:
    """Equity-segment holidays, cached for 12 hours (10 minutes after a failure). Blocking."""
    global _holidays
    if _holidays and _holidays[0] > time.monotonic():
        return _holidays[1]
    days: frozenset[date] = frozenset()
    ttl = 600
    try:
        from nselib import trading_holiday_calendar

        table = trading_holiday_calendar()
        equities = table[table["Product"] == "Equities"]
        days = frozenset(datetime.strptime(str(v), "%d-%b-%Y").date() for v in equities["tradingDate"])
        ttl = 12 * 3600
    except Exception as exc:  # NSElib raises many types; the calendar is an optimisation only.
        logger.warning("NSE holiday calendar unavailable, using weekdays only: %s", exc)
    _holidays = (time.monotonic() + ttl, days)
    return days


def is_session(day: date, holidays: frozenset[date] = frozenset()) -> bool:
    return day.weekday() < 5 and day not in holidays


def latest_expected_session(now: datetime | None = None, holidays: frozenset[date] = frozenset()) -> date:
    current = (now or datetime.now(timezone.utc)).astimezone(IST)
    day = current.date() if current.hour >= EOD_PUBLISH_HOUR else current.date() - timedelta(days=1)
    while not is_session(day, holidays):
        day -= timedelta(days=1)
    return day


def sessions_between(after: date, until: date, holidays: frozenset[date] = frozenset()) -> list[date]:
    """Expected sessions in (after, until]."""
    days = [after + timedelta(days=n) for n in range(1, (until - after).days + 1)]
    return [day for day in days if is_session(day, holidays)]


def market_status(now: datetime | None = None, holidays: frozenset[date] = frozenset()) -> str:
    current = (now or datetime.now(timezone.utc)).astimezone(IST)
    if not is_session(current.date(), holidays):
        return "CLOSED"
    minutes = current.hour * 60 + current.minute
    return "OPEN" if 9 * 60 + 15 <= minutes < 15 * 60 + 30 else "CLOSED"


def months_before(day: date, months: int) -> date:
    """Calendar-month offset, clamped to the last day of a shorter month."""
    index = day.year * 12 + day.month - 1 - months
    year, month = divmod(index, 12)
    month += 1
    next_month = date(year + month // 12, month % 12 + 1, 1)
    return date(year, month, min(day.day, (next_month - timedelta(days=1)).day))
