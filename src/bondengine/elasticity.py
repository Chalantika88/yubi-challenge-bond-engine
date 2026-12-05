"""Price elasticity of demand for a bond quote.

Constant-elasticity demand  Q(P) = A * P^e   (e < 0 for normal demand) is fitted
by OLS in log-log space, which is exact (zero residual) on noise-free data.
A monopolist-style markup follows from  P* = c * e / (1 + e)  (needs e < -1).
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class DemandModel:
    scale: float          # A
    elasticity: float     # e
    r_squared: float

    def quantity(self, price: float) -> float:
        return self.scale * price ** self.elasticity

    def revenue(self, price: float) -> float:
        return price * self.quantity(price)

    def optimal_price(self, unit_cost: float) -> float:
        if self.elasticity >= -1.0:
            raise ValueError("demand is inelastic (e >= -1): no finite revenue-maximising markup")
        return unit_cost * self.elasticity / (1.0 + self.elasticity)


def point_elasticity_from_yield(dirty: float, mod_duration: float, yield_elasticity: float,
                                y: float) -> float:
    """Chain rule: dlnQ/dlnP = (dlnQ/dlny) / (dlnP/dlny) with dlnP/dlny = -D_mod * y."""
    return yield_elasticity / (-mod_duration * y)


def arc_elasticity(p1: float, q1: float, p2: float, q2: float) -> float:
    return ((q2 - q1) / (q2 + q1)) / ((p2 - p1) / (p2 + p1))


def fit_demand(prices, quantities) -> DemandModel:
    if len(prices) != len(quantities) or len(prices) < 2:
        raise ValueError("need >= 2 matching (price, quantity) observations")
    if any(p <= 0 for p in prices) or any(q <= 0 for q in quantities):
        raise ValueError("prices and quantities must be positive")
    x = [math.log(p) for p in prices]
    y = [math.log(q) for q in quantities]
    n = len(x)
    mx, my = sum(x) / n, sum(y) / n
    sxx = sum((a - mx) ** 2 for a in x)
    if sxx == 0:
        raise ValueError("prices have no variation")
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    e = sxy / sxx
    c = my - e * mx
    ss_tot = sum((b - my) ** 2 for b in y)
    ss_res = sum((b - (c + e * a)) ** 2 for a, b in zip(x, y))
    r2 = 1.0 if ss_tot == 0 else 1.0 - ss_res / ss_tot
    return DemandModel(math.exp(c), e, r2)
