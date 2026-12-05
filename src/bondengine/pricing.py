"""Yield <-> price maths, accrued interest and risk measures.

Street convention, periodic compounding at the coupon frequency f:

    dirty(y) = sum_j CF_j * (1 + y/f)^-(w + j)         j = 0..n-1
    clean    = dirty - accrued
    w        = days(settle, next coupon) / days(reference period)

A `Plan` freezes everything that does not depend on the yield (exponents,
amounts, accrued) so repeated pricing / root-finding is a tight loop.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal

from .bond import Bond, accrued_interest, build_schedule, locate_period, remaining_fraction
from .calendar import Calendar

MIN_YIELD_FACTOR = -0.5     # lower yield bound = -0.5 * freq  (1 + y/f >= 0.5)
MAX_YIELD = 10.0            # 1000 % p.a.


@dataclass(frozen=True)
class Plan:
    exps: tuple
    amts: tuple
    accrued: float
    freq: int
    coupon: float
    notional: float


def build_plan(bond: Bond, settle: date, cal: Calendar) -> Plan:
    periods = build_schedule(bond, cal)
    k = locate_period(periods, settle)
    w = remaining_fraction(bond, periods[k], settle)
    exps = tuple(w + j for j in range(len(periods) - k))
    amts = [p.amount for p in periods[k:]]
    amts[-1] += bond.redemption
    return Plan(exps, tuple(amts), accrued_interest(bond, periods, settle),
                bond.freq, bond.coupon, bond.notional)


def dirty_from_yield(plan: Plan, y: float) -> float:
    v = 1.0 + y / plan.freq
    if v <= 0.0:
        raise ValueError("yield below domain (1 + y/f must be > 0)")
    return sum(a * v ** (-t) for a, t in zip(plan.amts, plan.exps))


def clean_from_yield(plan: Plan, y: float) -> float:
    return dirty_from_yield(plan, y) - plan.accrued


def _dirty_and_slope(plan: Plan, y: float) -> tuple[float, float]:
    f = plan.freq
    v = 1.0 + y / f
    p = d = 0.0
    for a, t in zip(plan.amts, plan.exps):
        x = a * v ** (-t)
        p += x
        d -= x * t / (f * v)
    return p, d


def yield_from_dirty(plan: Plan, dirty: float, tol: float = 1e-13, max_iter: int = 200) -> float:
    """Safeguarded Newton: always keeps a bracket, falls back to bisection."""
    if dirty <= 0:
        raise ValueError("price must be positive")
    lo, hi = MIN_YIELD_FACTOR * plan.freq, MAX_YIELD
    if not (dirty_from_yield(plan, hi) <= dirty <= dirty_from_yield(plan, lo)):
        raise ValueError("price outside solvable yield range")
    y = min(max(plan.coupon if plan.coupon > 0 else 0.05, lo), hi)
    for _ in range(max_iter):
        p, slope = _dirty_and_slope(plan, y)
        err = p - dirty
        if abs(err) <= tol * max(1.0, dirty):
            return y
        if err > 0:           # price too high -> yield too low
            lo = y
        else:
            hi = y
        nxt = y - err / slope if slope else lo - 1
        y = nxt if lo < nxt < hi else 0.5 * (lo + hi)
    raise RuntimeError("yield solver failed to converge")


@dataclass(frozen=True)
class Risk:
    macaulay: float
    modified: float
    convexity: float
    dv01: float          # price change per 1bp, per 100 notional


def risk_measures(plan: Plan, y: float) -> Risk:
    f = plan.freq
    v = 1.0 + y / f
    p = d1 = d2 = 0.0
    for a, t in zip(plan.amts, plan.exps):
        x = a * v ** (-t)
        p += x
        d1 += x * t / (f * v)
        d2 += x * t * (t + 1.0) / (f * f * v * v)
    mod = d1 / p
    return Risk(macaulay=mod * v, modified=mod, convexity=d2 / p, dv01=mod * p * 1e-4)


def quote(price: float, places: int = 6) -> Decimal:
    """Market-quote rounding (banker's rounding on the decimal repr)."""
    return Decimal(repr(price)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_EVEN)
