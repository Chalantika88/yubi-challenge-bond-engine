import math
import random
import unittest
from datetime import date

import context  # noqa: F401
from bondengine.bond import Bond
from bondengine.calendar import BDC, Calendar
from bondengine.daycount import DayCount as DC
from bondengine.pricing import (build_plan, clean_from_yield, dirty_from_yield, quote,
                                risk_measures, yield_from_dirty)

CAL = Calendar()


def plan_for(issue, mat, cpn, f=2, dc=DC.THIRTY_360_US, settle=None):
    b = Bond("T", issue, mat, cpn, f, dc, BDC.NONE)
    return build_plan(b, settle or issue, CAL)


class PricingTests(unittest.TestCase):
    def test_zero_coupon_closed_form(self):
        p = plan_for(date(2026, 12, 15), date(2031, 12, 15), 0.0)
        self.assertAlmostEqual(dirty_from_yield(p, 0.06), 100 / 1.03 ** 10, places=12)

    def test_par_bond_prices_at_par_on_coupon_date(self):
        p = plan_for(date(2026, 12, 15), date(2031, 12, 15), 0.06, settle=date(2027, 6, 15))
        self.assertEqual(p.accrued, 0.0)
        self.assertAlmostEqual(clean_from_yield(p, 0.06), 100.0, places=10)

    def test_zero_yield_is_sum_of_cashflows(self):
        p = plan_for(date(2026, 12, 15), date(2029, 12, 15), 0.05)
        self.assertAlmostEqual(dirty_from_yield(p, 0.0), 100 + 6 * 2.5, places=12)

    def test_dirty_equals_clean_plus_accrued(self):
        p = plan_for(date(2026, 1, 15), date(2031, 1, 15), 0.07, settle=date(2026, 12, 7))
        self.assertAlmostEqual(dirty_from_yield(p, 0.065) - clean_from_yield(p, 0.065), p.accrued, places=12)

    def test_accrued_zero_on_coupon_positive_day_before(self):
        base = dict(issue=date(2026, 1, 15), mat=date(2031, 1, 15), cpn=0.06)
        self.assertEqual(plan_for(**base, settle=date(2026, 7, 15)).accrued, 0.0)
        self.assertGreater(plan_for(**base, settle=date(2026, 7, 14)).accrued, 2.9)

    def test_price_strictly_decreasing_in_yield(self):
        p = plan_for(date(2024, 3, 31), date(2034, 3, 31), 0.08, f=4, dc=DC.ACT_365F, settle=date(2026, 12, 7))
        ys = [-0.02, 0.0, 0.03, 0.06, 0.1, 0.2, 0.5]
        ps = [dirty_from_yield(p, y) for y in ys]
        self.assertTrue(all(a > b for a, b in zip(ps, ps[1:])))

    def test_yield_roundtrip_random_bonds(self):
        rng = random.Random(11)
        dcs = list(DC)
        for _ in range(400):
            f = rng.choice([1, 2, 4, 12])
            dc = rng.choice(dcs)
            issue = date(2020, 1, 1).replace(day=rng.randint(1, 28), month=rng.randint(1, 12))
            mat = date(rng.randint(2028, 2045), rng.randint(1, 12), rng.randint(1, 28))
            p = plan_for(issue, mat, rng.uniform(0, 0.12), f, dc, settle=date(2026, 12, 7))
            y = rng.uniform(-0.01, 0.25)
            target = dirty_from_yield(p, y)
            self.assertAlmostEqual(yield_from_dirty(p, target), y, places=9)

    def test_negative_yield(self):
        p = plan_for(date(2026, 12, 15), date(2028, 12, 15), 0.0)
        y = yield_from_dirty(p, 101.5)
        self.assertLess(y, 0.0)
        self.assertAlmostEqual(dirty_from_yield(p, y), 101.5, places=10)

    def test_solver_rejects_unpriceable(self):
        p = plan_for(date(2026, 12, 15), date(2028, 12, 15), 0.05)
        for bad in (-1.0, 0.0):
            with self.assertRaises(ValueError):
                yield_from_dirty(p, bad)
        with self.assertRaises(ValueError):
            yield_from_dirty(p, 1e-9)         # would need y > 1000 %
        with self.assertRaises(ValueError):
            yield_from_dirty(p, 1e9)          # would need y < lower bound

    def test_yield_below_domain_raises(self):
        p = plan_for(date(2026, 12, 15), date(2028, 12, 15), 0.05)
        with self.assertRaises(ValueError):
            dirty_from_yield(p, -2.5)

    def test_risk_zero_coupon(self):
        p = plan_for(date(2026, 12, 15), date(2031, 12, 15), 0.0)
        r = risk_measures(p, 0.06)
        self.assertAlmostEqual(r.macaulay, 5.0, places=12)
        self.assertAlmostEqual(r.modified, 5.0 / 1.03, places=12)

    def test_risk_matches_finite_differences(self):
        p = plan_for(date(2024, 11, 1), date(2034, 11, 1), 0.072, dc=DC.ACT_ACT_ISDA, settle=date(2026, 12, 7))
        y, h = 0.07, 1e-5
        p0, up, dn = (dirty_from_yield(p, y + k) for k in (0, h, -h))
        r = risk_measures(p, y)
        self.assertAlmostEqual(r.modified, -(up - dn) / (2 * h * p0), places=6)
        self.assertAlmostEqual(r.convexity, (up + dn - 2 * p0) / (h * h * p0), places=3)
        self.assertGreater(r.convexity, 0)
        self.assertAlmostEqual(r.dv01, (dn - up) / 2 * 1e-4 / h * 1.0, delta=1e-6)

    def test_quote_rounding_half_even(self):
        self.assertEqual(str(quote(99.1234565, 6)), "99.123456")
        self.assertEqual(str(quote(99.1234575, 6)), "99.123458")

    def test_settlement_bounds(self):
        b = Bond("T", date(2026, 1, 15), date(2028, 1, 15), 0.06, 2, DC.THIRTY_360_US, BDC.NONE)
        with self.assertRaises(ValueError):
            build_plan(b, date(2028, 1, 15), CAL)
        with self.assertRaises(ValueError):
            build_plan(b, date(2026, 1, 14), CAL)


if __name__ == "__main__":
    unittest.main()
