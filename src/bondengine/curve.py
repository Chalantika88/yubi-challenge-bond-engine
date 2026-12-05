"""Market data: zero curve (continuous compounding, linear in zero rate)."""
from __future__ import annotations

import csv
import math
from bisect import bisect_right
from dataclasses import dataclass
from datetime import date

from .bond import build_schedule, locate_period
from .calendar import Calendar
from .bond import Bond
from .pricing import Plan


@dataclass(frozen=True)
class ZeroCurve:
    tenors: tuple      # years, strictly increasing
    rates: tuple       # continuously-compounded zero rates (decimal)

    def __post_init__(self):
        if len(self.tenors) != len(self.rates) or not self.tenors:
            raise ValueError("curve needs matching, non-empty tenors/rates")
        if any(b <= a for a, b in zip(self.tenors, self.tenors[1:])):
            raise ValueError("tenors must be strictly increasing")

    def zero(self, t: float) -> float:
        ts, rs = self.tenors, self.rates
        if t <= ts[0]:
            return rs[0]
        if t >= ts[-1]:
            return rs[-1]
        i = bisect_right(ts, t)
        w = (t - ts[i - 1]) / (ts[i] - ts[i - 1])
        return rs[i - 1] + w * (rs[i] - rs[i - 1])

    def df(self, t: float) -> float:
        return math.exp(-self.zero(t) * t)


def load_curve(path: str) -> ZeroCurve:
    with open(path, newline="") as fh:
        rows = sorted((float(r["tenor_years"]), float(r["zero_rate"])) for r in csv.DictReader(fh))
    return ZeroCurve(tuple(r[0] for r in rows), tuple(r[1] for r in rows))


def dirty_on_curve(bond: Bond, settle: date, cal: Calendar, curve: ZeroCurve,
                   spread: float = 0.0) -> float:
    """Discount every remaining cash-flow at its *adjusted* pay date (ACT/365F time)."""
    periods = build_schedule(bond, cal)
    k = locate_period(periods, settle)
    total = 0.0
    last = len(periods) - 1
    for j in range(k, len(periods)):
        p = periods[j]
        amt = p.amount + (bond.redemption if j == last else 0.0)
        t = max((p.pay_date - settle).days, 0) / 365.0
        total += amt * curve.df(t) * math.exp(-spread * t)
    return total
