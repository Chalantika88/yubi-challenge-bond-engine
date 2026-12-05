"""Day-count conventions.

Two primitives are exposed:

* ``days_measure``  - the day count used to measure a period (actual or 30/360 days)
* ``year_fraction`` - accrual year-fraction between ``start`` and ``d`` inside a
  (possibly stub) period whose *reference* regular period is ``ref_start..ref_end``.

For ICMA-style and 30/360 conventions the accrual is expressed relative to the
reference period (``measure(start,d) / (measure(ref) * freq)``) so a full regular
period always accrues exactly ``1/freq`` - no end-of-February drift.
"""
from __future__ import annotations

import calendar
from datetime import date
from enum import Enum


class DayCount(str, Enum):
    ACT_360 = "ACT/360"
    ACT_365F = "ACT/365F"
    ACT_ACT_ISDA = "ACT/ACT ISDA"
    ACT_ACT_ICMA = "ACT/ACT ICMA"
    THIRTY_360_US = "30/360 US"
    THIRTY_E_360 = "30E/360"

    @classmethod
    def parse(cls, text: str) -> "DayCount":
        key = text.strip().upper().replace(" ", "")
        for member in cls:
            if member.value.upper().replace(" ", "") == key:
                return member
        raise ValueError(f"unknown day-count convention: {text!r}")


def _last_day_of_feb(d: date) -> bool:
    return d.month == 2 and d.day == calendar.monthrange(d.year, 2)[1]


def days_30_360_us(d1: date, d2: date) -> int:
    a, b = d1.day, d2.day
    if _last_day_of_feb(d1) and _last_day_of_feb(d2):
        b = 30
    if _last_day_of_feb(d1):
        a = 30
    if b == 31 and a >= 30:
        b = 30
    if a == 31:
        a = 30
    return 360 * (d2.year - d1.year) + 30 * (d2.month - d1.month) + (b - a)


def days_30e_360(d1: date, d2: date) -> int:
    a, b = min(d1.day, 30), min(d2.day, 30)
    return 360 * (d2.year - d1.year) + 30 * (d2.month - d1.month) + (b - a)


def days_measure(dc: DayCount, d1: date, d2: date) -> int:
    if dc is DayCount.THIRTY_360_US:
        return days_30_360_us(d1, d2)
    if dc is DayCount.THIRTY_E_360:
        return days_30e_360(d1, d2)
    return (d2 - d1).days


def _days_in_year(y: int) -> int:
    return 366 if calendar.isleap(y) else 365


def _act_act_isda(d1: date, d2: date) -> float:
    if d1 == d2:
        return 0.0
    if d1.year == d2.year:
        return (d2 - d1).days / _days_in_year(d1.year)
    tail1 = (date(d1.year + 1, 1, 1) - d1).days / _days_in_year(d1.year)
    tail2 = (d2 - date(d2.year, 1, 1)).days / _days_in_year(d2.year)
    return tail1 + (d2.year - d1.year - 1) + tail2


def year_fraction(dc: DayCount, start: date, d: date,
                  ref_start: date, ref_end: date, freq: int) -> float:
    if d < start:
        raise ValueError("year_fraction: d < start")
    if dc is DayCount.ACT_360:
        return (d - start).days / 360.0
    if dc is DayCount.ACT_365F:
        return (d - start).days / 365.0
    if dc is DayCount.ACT_ACT_ISDA:
        return _act_act_isda(start, d)
    ref = days_measure(dc, ref_start, ref_end)
    if ref <= 0:
        raise ValueError("degenerate reference period")
    return days_measure(dc, start, d) / (ref * freq)
