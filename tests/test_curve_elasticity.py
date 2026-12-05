import math
import unittest
from datetime import date

import context  # noqa: F401
from bondengine.bond import Bond
from bondengine.calendar import BDC, Calendar
from bondengine.curve import ZeroCurve, dirty_on_curve
from bondengine.daycount import DayCount as DC
from bondengine.elasticity import arc_elasticity, fit_demand


class CurveTests(unittest.TestCase):
    def test_flat_curve_discounting(self):
        c = ZeroCurve((1.0, 10.0), (0.05, 0.05))
        for t in (0.0, 0.5, 3.0, 25.0):
            self.assertAlmostEqual(c.df(t), math.exp(-0.05 * t), places=14)

    def test_interpolation_and_flat_extrapolation(self):
        c = ZeroCurve((1.0, 3.0), (0.04, 0.06))
        self.assertAlmostEqual(c.zero(2.0), 0.05, places=15)
        self.assertEqual(c.zero(0.1), 0.04)
        self.assertEqual(c.zero(50.0), 0.06)

    def test_rejects_bad_curves(self):
        with self.assertRaises(ValueError):
            ZeroCurve((2.0, 1.0), (0.05, 0.05))
        with self.assertRaises(ValueError):
            ZeroCurve((), ())
        with self.assertRaises(ValueError):
            ZeroCurve((1.0,), (0.05, 0.06))

    def test_zero_coupon_on_flat_curve_closed_form(self):
        b = Bond("Z", date(2026, 12, 15), date(2031, 12, 15), 0.0, 2, DC.THIRTY_360_US, BDC.NONE)
        c = ZeroCurve((1.0,), (0.07,))
        t = (date(2031, 12, 15) - date(2026, 12, 15)).days / 365
        got = dirty_on_curve(b, date(2026, 12, 15), Calendar(), c)
        self.assertAlmostEqual(got, 100 * math.exp(-0.07 * t), places=10)

    def test_spread_lowers_price(self):
        b = Bond("Z", date(2026, 1, 15), date(2031, 1, 15), 0.06, 2, DC.THIRTY_360_US, BDC.FOLLOWING)
        c = ZeroCurve((1.0,), (0.06,))
        s = date(2026, 12, 7)
        self.assertGreater(dirty_on_curve(b, s, Calendar(), c), dirty_on_curve(b, s, Calendar(), c, 0.01))


class ElasticityTests(unittest.TestCase):
    def test_recovers_exact_elasticity(self):
        prices = [95.0, 98.0, 100.0, 103.0, 107.0]
        qty = [500 * p ** -2.5 for p in prices]
        m = fit_demand(prices, qty)
        self.assertAlmostEqual(m.elasticity, -2.5, places=10)
        self.assertAlmostEqual(m.scale, 500, places=4)
        self.assertAlmostEqual(m.r_squared, 1.0, places=12)

    def test_optimal_price_formula(self):
        m = fit_demand([1.0, 2.0, 4.0], [8.0, 2.0, 0.5])         # e = -2
        self.assertAlmostEqual(m.elasticity, -2.0, places=12)
        self.assertAlmostEqual(m.optimal_price(10.0), 20.0, places=10)
        # it really maximises profit (p-c)*Q(p)
        profit = lambda p: (p - 10.0) * m.quantity(p)
        self.assertGreater(profit(20.0), max(profit(19.0), profit(21.0)))

    def test_inelastic_has_no_finite_optimum(self):
        m = fit_demand([1.0, 2.0, 4.0], [4.0, 3.0, 2.0])
        self.assertGreater(m.elasticity, -1.0)
        with self.assertRaises(ValueError):
            m.optimal_price(1.0)

    def test_arc_elasticity_sign_and_input_validation(self):
        self.assertLess(arc_elasticity(100, 1000, 101, 950), 0)
        for bad in (([1.0], [1.0]), ([1.0, 1.0], [1.0, 2.0]), ([1.0, -2.0], [1.0, 2.0]), ([1.0, 2.0], [0.0, 1.0])):
            with self.assertRaises(ValueError):
                fit_demand(*bad)


if __name__ == "__main__":
    unittest.main()
