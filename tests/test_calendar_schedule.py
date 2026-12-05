import unittest
from datetime import date

import context  # noqa: F401
from bondengine.bond import Bond, build_schedule, locate_period
from bondengine.calendar import BDC, Calendar, add_months
from bondengine.daycount import DayCount as DC

CAL = Calendar(frozenset({date(2026, 12, 25)}))


def mk(issue, mat, cpn=0.06, f=2, dc=DC.THIRTY_360_US, bdc=BDC.NONE):
    return Bond("T", issue, mat, cpn, f, dc, bdc)


class CalendarTests(unittest.TestCase):
    def test_add_months_clips_and_eom(self):
        self.assertEqual(add_months(date(2027, 1, 31), 1), date(2027, 2, 28))
        self.assertEqual(add_months(date(2028, 1, 31), 1), date(2028, 2, 29))
        self.assertEqual(add_months(date(2027, 2, 28), 6, eom=True), date(2027, 8, 31))
        self.assertEqual(add_months(date(2026, 12, 15), -14), date(2025, 10, 15))

    def test_business_day_conventions(self):
        sat = date(2026, 12, 26)
        self.assertEqual(CAL.adjust(sat, BDC.FOLLOWING), date(2026, 12, 28))
        self.assertEqual(CAL.adjust(sat, BDC.PRECEDING), date(2026, 12, 24))   # 25th is a holiday
        sun = date(2027, 1, 31)
        self.assertEqual(CAL.adjust(sun, BDC.FOLLOWING), date(2027, 2, 1))
        self.assertEqual(CAL.adjust(sun, BDC.MOD_FOLLOWING), date(2027, 1, 29))  # stays in month
        self.assertEqual(CAL.adjust(sat, BDC.NONE), sat)

    def test_parse_bdc(self):
        self.assertIs(BDC.parse("Mod Following"), BDC.MOD_FOLLOWING)


class ScheduleTests(unittest.TestCase):
    def test_regular_schedule(self):
        ps = build_schedule(mk(date(2026, 1, 15), date(2028, 1, 15)), CAL)
        self.assertEqual(len(ps), 4)
        self.assertTrue(all(p.is_regular for p in ps))
        self.assertTrue(all(abs(p.amount - 3.0) < 1e-12 for p in ps))
        self.assertEqual([p.end for p in ps][-1], date(2028, 1, 15))

    def test_periods_are_contiguous(self):
        ps = build_schedule(mk(date(2026, 9, 20), date(2033, 3, 15)), CAL)
        for a, b in zip(ps, ps[1:]):
            self.assertEqual(a.end, b.start)

    def test_first_stub_amount(self):
        ps = build_schedule(mk(date(2026, 9, 20), date(2033, 3, 15), cpn=0.08), CAL)
        self.assertFalse(ps[0].is_regular)
        self.assertEqual(ps[0].start, date(2026, 9, 20))
        self.assertEqual(ps[0].ref_start, date(2026, 9, 15))
        self.assertAlmostEqual(ps[0].amount, 100 * 0.08 * 175 / (180 * 2), places=12)

    def test_end_of_month_rule(self):
        ends = {p.end for p in build_schedule(mk(date(2020, 2, 29), date(2030, 2, 28)), CAL)}
        self.assertIn(date(2029, 8, 31), ends)
        self.assertIn(date(2029, 2, 28), ends)

    def test_no_drift_over_long_schedule(self):
        ps = build_schedule(mk(date(2026, 6, 30), date(2056, 6, 30), f=12), CAL)
        self.assertEqual(len(ps), 360)
        self.assertEqual(ps[0].end, date(2026, 7, 31))     # EOM anchored to maturity

    def test_pay_date_adjusted_accrual_not(self):
        b = mk(date(2026, 6, 26), date(2027, 6, 26), bdc=BDC.FOLLOWING)  # 26 Dec 2026 = Sat
        ps = build_schedule(b, CAL)
        p = next(p for p in ps if p.end == date(2026, 12, 26))
        self.assertEqual(p.pay_date, date(2026, 12, 28))
        self.assertAlmostEqual(p.amount, 3.0, places=12)

    def test_locate_period_excludes_coupon_on_settle(self):
        ps = build_schedule(mk(date(2026, 1, 15), date(2028, 1, 15)), CAL)
        self.assertEqual(ps[locate_period(ps, date(2026, 7, 15))].start, date(2026, 7, 15))
        with self.assertRaises(ValueError):
            locate_period(ps, date(2028, 1, 15))
        with self.assertRaises(ValueError):
            locate_period(ps, date(2025, 12, 31))

    def test_bond_validation(self):
        with self.assertRaises(ValueError):
            mk(date(2026, 1, 1), date(2027, 1, 1), f=3)
        with self.assertRaises(ValueError):
            mk(date(2026, 1, 1), date(2027, 1, 1), cpn=-0.01)
        with self.assertRaises(ValueError):
            mk(date(2027, 1, 1), date(2027, 1, 1))


if __name__ == "__main__":
    unittest.main()
