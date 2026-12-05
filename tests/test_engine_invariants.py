import random
import unittest
from datetime import date

import context  # noqa: F401
from bondengine.bond import Bond
from bondengine.calendar import Calendar
from bondengine.cli import synthetic_rows
from bondengine.curve import ZeroCurve
from bondengine.engine import analyse, parse_bond, price_batch
from bondengine.pricing import build_plan, clean_from_yield

SETTLE = date(2026, 12, 7)
CAL = Calendar(frozenset({date(2026, 12, 25)}))
CURVE = ZeroCurve((0.5, 2.0, 10.0), (0.062, 0.067, 0.073))
GOOD = {"bond_id": "G", "issue": "2026-02-15", "maturity": "2036-02-15", "coupon": "0.069",
        "freq": "2", "daycount": "30/360 US", "bdc": "MODFOLLOWING", "market_clean": "99.25"}


class EngineInvariantTests(unittest.TestCase):
    def test_roundtrip_invariant_on_random_book(self):
        rows = synthetic_rows(800, SETTLE, seed=3)
        for res, row in zip(price_batch(rows, SETTLE, CAL, CURVE), rows):
            if res["status"] != "OK":
                self.assertIn("outside solvable yield range", res["error"])   # only no-arbitrage rejects
                continue
            bond, mkt = parse_bond(row)
            plan = build_plan(bond, SETTLE, CAL)
            self.assertAlmostEqual(clean_from_yield(plan, res["ytm"]), mkt, places=8)
            self.assertGreaterEqual(res["accrued"], 0.0)
            self.assertLessEqual(res["accrued"], bond.notional * bond.coupon * 1.0 + 1e-9)
            self.assertGreater(res["modified"], 0.0)
            self.assertGreater(res["convexity"], 0.0)
            self.assertGreater(res["dv01"], 0.0)

    def test_batch_isolates_bad_rows_and_keeps_order(self):
        bad_date = dict(GOOD, bond_id="B1", maturity="not-a-date")
        matured = dict(GOOD, bond_id="B2", issue="2015-01-01", maturity="2025-01-01")
        bad_freq = dict(GOOD, bond_id="B3", freq="5")
        missing = {"bond_id": "B4"}
        out = price_batch([bad_date, GOOD, matured, bad_freq, missing], SETTLE, CAL, CURVE)
        self.assertEqual([o["bond_id"] for o in out], ["B1", "G", "B2", "B3", "B4"])
        self.assertEqual([o["status"] for o in out], ["ERROR", "OK", "ERROR", "ERROR", "ERROR"])

    def test_parallel_equals_serial_bit_for_bit(self):
        rows = synthetic_rows(120, SETTLE, seed=5)
        a = price_batch(rows, SETTLE, CAL, CURVE, workers=1)
        b = price_batch(rows, SETTLE, CAL, CURVE, workers=2, chunk=25)
        self.assertEqual(a, b)

    def test_repeatable_across_runs(self):
        rows = synthetic_rows(60, SETTLE, seed=9)
        self.assertEqual(price_batch(rows, SETTLE, CAL, CURVE), price_batch(rows, SETTLE, CAL, CURVE))

    def test_rich_cheap_sign_convention(self):
        cheap = dict(GOOD, market_clean="80.0")
        rich = dict(GOOD, market_clean="120.0")
        self.assertGreater(analyse(cheap, SETTLE, CAL, CURVE)["rich_cheap"], 0)
        self.assertLess(analyse(rich, SETTLE, CAL, CURVE)["rich_cheap"], 0)

    def test_no_market_price_still_gives_curve_analytics(self):
        r = analyse(dict(GOOD, market_clean=""), SETTLE, CAL, CURVE)
        self.assertEqual(r["status"], "OK")
        self.assertEqual(r["ytm"], "")
        self.assertNotEqual(r["curve_ytm"], "")
        self.assertGreater(r["modified"], 0)

    def test_higher_yield_never_raises_price_across_book(self):
        rng = random.Random(21)
        for row in synthetic_rows(200, SETTLE, seed=17):
            bond, _ = parse_bond(row)
            plan = build_plan(bond, SETTLE, CAL)
            from bondengine.pricing import dirty_from_yield
            y = rng.uniform(-0.01, 0.2)
            self.assertGreater(dirty_from_yield(plan, y), dirty_from_yield(plan, y + 0.001))


if __name__ == "__main__":
    unittest.main()
