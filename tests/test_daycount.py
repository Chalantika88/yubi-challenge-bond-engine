import random
import unittest
from datetime import date, timedelta

import context  # noqa: F401
from bondengine.daycount import DayCount as DC, days_measure, year_fraction


def yf(dc, a, b, f=2, ra=None, rb=None):
    return year_fraction(dc, a, b, ra or a, rb or b, f)


class DayCountTests(unittest.TestCase):
    def test_act365f_leap_year(self):
        self.assertAlmostEqual(yf(DC.ACT_365F, date(2024, 1, 1), date(2025, 1, 1)), 366 / 365, places=15)

    def test_act360(self):
        self.assertEqual(yf(DC.ACT_360, date(2026, 1, 1), date(2026, 4, 2)), 91 / 360)

    def test_isda_spans_leap_boundary(self):
        got = yf(DC.ACT_ACT_ISDA, date(2023, 7, 1), date(2024, 7, 1))
        self.assertAlmostEqual(got, 184 / 365 + 182 / 366, places=14)

    def test_30_360_us_vs_30e(self):
        self.assertEqual(days_measure(DC.THIRTY_360_US, date(2024, 1, 31), date(2024, 3, 31)), 60)
        self.assertEqual(days_measure(DC.THIRTY_360_US, date(2024, 1, 28), date(2024, 3, 31)), 63)
        self.assertEqual(days_measure(DC.THIRTY_E_360, date(2024, 1, 28), date(2024, 3, 31)), 62)

    def test_30_360_us_end_of_february(self):
        self.assertEqual(days_measure(DC.THIRTY_360_US, date(2024, 2, 29), date(2024, 8, 31)), 180)
        self.assertEqual(days_measure(DC.THIRTY_360_US, date(2023, 2, 28), date(2023, 8, 31)), 180)

    def test_regular_period_is_exactly_one_over_freq(self):
        for dc in (DC.ACT_ACT_ICMA, DC.THIRTY_360_US, DC.THIRTY_E_360):
            for f, (a, b) in ((2, (date(2026, 8, 31), date(2027, 2, 28))),
                              (4, (date(2024, 2, 29), date(2024, 5, 29)))):
                self.assertEqual(yf(dc, a, b, f), 1.0 / f, msg=f"{dc} f={f}")

    def test_additivity_actual_conventions(self):
        rng = random.Random(1)
        for dc in (DC.ACT_360, DC.ACT_365F, DC.ACT_ACT_ISDA):
            for _ in range(300):
                a = date(2000, 1, 1) + timedelta(days=rng.randint(0, 9000))
                b = a + timedelta(days=rng.randint(0, 900))
                c = b + timedelta(days=rng.randint(0, 900))
                self.assertAlmostEqual(yf(dc, a, b) + yf(dc, b, c), yf(dc, a, c), places=12)

    def test_zero_length_and_reversed(self):
        d = date(2026, 5, 5)
        for dc in DC:
            self.assertEqual(yf(dc, d, d, ra=date(2026, 3, 5), rb=date(2026, 9, 5)), 0.0)
        with self.assertRaises(ValueError):
            yf(DC.ACT_360, date(2026, 5, 6), date(2026, 5, 5))

    def test_parse(self):
        self.assertIs(DC.parse(" act/act icma "), DC.ACT_ACT_ICMA)
        with self.assertRaises(ValueError):
            DC.parse("ACT/999")


if __name__ == "__main__":
    unittest.main()
