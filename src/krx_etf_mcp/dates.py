"""YYYYMMDD helpers. Dependency-free so they stay unit-testable."""

from __future__ import annotations

import calendar
import datetime as dt


def to_date(value: str | dt.date) -> dt.date:
    """Parse ``YYYYMMDD`` (dashes tolerated) into a date."""
    if isinstance(value, dt.date):
        return value
    text = str(value).strip().replace("-", "")
    if len(text) != 8 or not text.isdigit():
        raise ValueError(f"Expected a YYYYMMDD date, got {value!r}")
    return dt.date(int(text[:4]), int(text[4:6]), int(text[6:]))


def fmt(value: dt.date) -> str:
    return value.strftime("%Y%m%d")


def months_before(date: dt.date, months: int) -> dt.date:
    """Same day-of-month N months back, clamped to the target month's length."""
    total = (date.year * 12 + date.month - 1) - months
    year, month = divmod(total, 12)
    day = min(date.day, calendar.monthrange(year, month + 1)[1])
    return dt.date(year, month + 1, day)


def next_day(value: str | dt.date) -> str:
    """The day after ``value``, as YYYYMMDD.

    Needed because the upstream ``endBasDt`` filter is *exclusive*: the spec
    reads "기준일자가 검색값보다 작은 데이터를 검색" (strictly less than),
    while ``beginBasDt`` is inclusive. Passing the end date verbatim silently
    drops the most recent day.
    """
    return fmt(to_date(value) + dt.timedelta(days=1))
