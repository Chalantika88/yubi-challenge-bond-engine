"""Term-sheet model and cash-flow schedule generation."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from functools import lru_cache

from .calendar import BDC, Calendar, add_months, is_last_day
from .daycount import DayCount, days_measure, year_fraction

VALID_FREQ = (1, 2, 4, 12)


@dataclass(frozen=True)
class Bond:
    bond_id: str
    issue: date
    maturity: date
    coupon: float              # annual rate as a decimal, e.g. 0.0725
    freq: int = 2
    daycount: DayCount = DayCount.THIRTY_360_US
    bdc: BDC = BDC.MOD_FOLLOWING
    redemption: float = 100.0
    notional: float = 100.0

    def __post_init__(self):
        if self.freq not in VALID_FREQ:
            raise ValueError(f"freq must be one of {VALID_FREQ}, got {self.freq}")
        if not (self.coupon >= 0.0):
            raise ValueError("coupon must be >= 0")
        if self.maturity <= self.issue:
            raise ValueError("maturity must be after issue")
        if self.notional <= 0 or self.redemption <= 0:
            raise ValueError("notional/redemption must be positive")


@dataclass(frozen=True)
class Period:
    start: date        # accrual start (issue date for a first stub)
    end: date          # unadjusted coupon date
    ref_start: date    # reference regular period (== start/end unless stub)
    ref_end: date
    pay_date: date     # business-day adjusted payment date
    amount: float      # coupon per `notional`

    @property
    def is_regular(self) -> bool:
        return self.start == self.ref_start and self.end == self.ref_end


def _unadjusted_dates(bond: Bond) -> list[date]:
    step = 12 // bond.freq
    eom = is_last_day(bond.maturity)
    dates = [bond.maturity]
    i = 1
    while True:                       # always derived from maturity -> no drift
        d = add_months(bond.maturity, -i * step, eom)
        dates.append(d)
        if d <= bond.issue:
            break
        i += 1
    dates.reverse()
    return dates


@lru_cache(maxsize=65536)
def build_schedule(bond: Bond, cal: Calendar) -> tuple[Period, ...]:
    dates = _unadjusted_dates(bond)
    periods = []
    for i in range(1, len(dates)):
        ref_s, ref_e = dates[i - 1], dates[i]
        start = max(ref_s, bond.issue)
        yf = year_fraction(bond.daycount, start, ref_e, ref_s, ref_e, bond.freq)
        amount = bond.notional * bond.coupon * yf
        periods.append(Period(start, ref_e, ref_s, ref_e,
                              cal.adjust(ref_e, bond.bdc), amount))
    return tuple(periods)


def locate_period(periods: tuple[Period, ...], settle: date) -> int:
    """Index of the period containing `settle` (a coupon due on settle is excluded)."""
    if settle < periods[0].start:
        raise ValueError("settlement before issue date")
    if settle >= periods[-1].end:
        raise ValueError("settlement on/after maturity")
    for k, p in enumerate(periods):
        if p.end > settle:
            return k
    raise AssertionError("unreachable")


def accrued_interest(bond: Bond, periods: tuple[Period, ...], settle: date) -> float:
    p = periods[locate_period(periods, settle)]
    return bond.notional * bond.coupon * year_fraction(
        bond.daycount, p.start, settle, p.ref_start, p.ref_end, bond.freq)


def remaining_fraction(bond: Bond, p: Period, settle: date) -> float:
    """w = (settle -> next coupon) / reference period length (street convention)."""
    return days_measure(bond.daycount, settle, p.end) / days_measure(
        bond.daycount, p.ref_start, p.ref_end)
