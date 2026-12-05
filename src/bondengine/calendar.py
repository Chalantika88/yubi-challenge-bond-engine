"""Business-day calendar and date arithmetic."""
from __future__ import annotations

import calendar as _cal
from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import Enum


class BDC(str, Enum):
    NONE = "NONE"
    FOLLOWING = "FOLLOWING"
    MOD_FOLLOWING = "MODFOLLOWING"
    PRECEDING = "PRECEDING"

    @classmethod
    def parse(cls, text: str) -> "BDC":
        key = text.strip().upper().replace(" ", "").replace("_", "")
        for m in cls:
            if m.value == key:
                return m
        raise ValueError(f"unknown business-day convention: {text!r}")


def is_last_day(d: date) -> bool:
    return d.day == _cal.monthrange(d.year, d.month)[1]


def add_months(d: date, n: int, eom: bool = False) -> date:
    y, m0 = divmod(d.year * 12 + d.month - 1 + n, 12)
    m = m0 + 1
    last = _cal.monthrange(y, m)[1]
    return date(y, m, last if eom else min(d.day, last))


@dataclass(frozen=True)
class Calendar:
    """Weekends + an explicit holiday set. Hashable so schedules can be memoised."""
    holidays: frozenset = field(default_factory=frozenset)

    def is_business_day(self, d: date) -> bool:
        return d.weekday() < 5 and d not in self.holidays

    def _roll(self, d: date, step: int) -> date:
        while not self.is_business_day(d):
            d += timedelta(days=step)
        return d

    def adjust(self, d: date, bdc: BDC) -> date:
        if bdc is BDC.NONE:
            return d
        if bdc is BDC.FOLLOWING:
            return self._roll(d, 1)
        if bdc is BDC.PRECEDING:
            return self._roll(d, -1)
        fwd = self._roll(d, 1)
        return fwd if fwd.month == d.month else self._roll(d, -1)

    def next_business_day(self, d: date) -> date:
        return self._roll(d + timedelta(days=1), 1)
