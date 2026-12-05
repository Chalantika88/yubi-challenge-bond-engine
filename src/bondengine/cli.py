"""CLI: `price`, `bench`, and `demo` (the one-command end-to-end run)."""
from __future__ import annotations

import argparse
import json
import os
import platform
import random
import statistics
import time
from datetime import date, timedelta
from pathlib import Path

from .bond import Bond, build_schedule
from .calendar import Calendar
from .curve import load_curve
from .elasticity import fit_demand
from .engine import analyse, load_holidays, load_rows, price_batch, write_results
from .pricing import build_plan, clean_from_yield, yield_from_dirty

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SETTLE = "2026-12-07"
DCS = ["30/360 US", "30E/360", "ACT/365F", "ACT/360", "ACT/ACT ICMA", "ACT/ACT ISDA"]
BDCS = ["FOLLOWING", "MODFOLLOWING", "PRECEDING", "NONE"]


def synthetic_rows(n: int, settle: date, seed: int = 7) -> list[dict]:
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        issue = settle - timedelta(days=rng.randint(30, 4000))
        maturity = settle + timedelta(days=rng.randint(60, 9000))
        rows.append({"bond_id": f"SYN{i}", "issue": issue, "maturity": maturity,
                     "coupon": round(rng.uniform(0.0, 0.12), 4), "freq": rng.choice([1, 2, 4, 12]),
                     "daycount": rng.choice(DCS), "bdc": rng.choice(BDCS),
                     "market_clean": round(rng.uniform(70, 125), 4)})
    return rows


def _pct(sorted_vals, q):
    return sorted_vals[min(len(sorted_vals) - 1, int(q * len(sorted_vals)))]


def run_benchmark(settle, cal, curve, n=20000, sample=3000, workers=None):
    """Cold = empty schedule cache (worst case); warm = schedules already memoised."""
    rows = synthetic_rows(n, settle)
    build_schedule.cache_clear()
    lat = []
    for r in rows[:sample]:                      # per-bond latency, cold cache
        t0 = time.perf_counter()
        analyse(r, settle, cal, curve)
        lat.append((time.perf_counter() - t0) * 1e6)
    lat.sort()
    build_schedule.cache_clear()
    t0 = time.perf_counter()
    res1 = price_batch(rows, settle, cal, curve, workers=1)
    t_cold = time.perf_counter() - t0
    t0 = time.perf_counter()
    price_batch(rows, settle, cal, curve, workers=1)
    t_warm = time.perf_counter() - t0
    cpus = os.cpu_count() or 1
    workers = workers or min(cpus, 8)
    par = None
    identical = None
    if workers > 1:
        t0 = time.perf_counter()
        resN = price_batch(rows, settle, cal, curve, workers=workers)
        par = round(n / (time.perf_counter() - t0))
        identical = res1 == resN
    ok = sum(1 for r in res1 if r["status"] == "OK")
    return {
        "bonds": n, "ok": ok, "rejected_invalid": n - ok, "cpu_count": cpus, "workers": workers,
        "python": platform.python_version(),
        "latency_us_cold_cache": {"p50": round(_pct(lat, .5), 1), "p95": round(_pct(lat, .95), 1),
                                  "p99": round(_pct(lat, .99), 1), "mean": round(statistics.fmean(lat), 1)},
        "throughput_per_s_single_cold": round(n / t_cold),
        "throughput_per_s_single_warm": round(n / t_warm),
        "throughput_per_s_parallel": par if par is not None else "n/a (1 CPU)",
        "parallel_identical_to_single": identical if identical is not None else "n/a (1 CPU)",
    }


def roundtrip_check(results, rows, settle, cal) -> int:
    """Invariant: price(yield(price)) == price for every priced bond."""
    from .engine import parse_bond
    worst = 0.0
    for res, row in zip(results, rows):
        if res["status"] != "OK" or res["ytm"] == "":
            continue
        bond, mkt = parse_bond(row)
        plan = build_plan(bond, settle, cal)
        worst = max(worst, abs(clean_from_yield(plan, res["ytm"]) - mkt))
    print(f"  round-trip max |price(yield(p)) - p| = {worst:.3e}")
    assert worst < 1e-9, "round-trip invariant violated"
    return 0


def cmd_price(a):
    settle = date.fromisoformat(a.settle)
    cal, curve = load_holidays(a.holidays), load_curve(a.curve) if a.curve else None
    rows = load_rows(a.bonds)
    res = price_batch(rows, settle, cal, curve, workers=a.workers)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    write_results(a.out, res)
    print(f"priced {len(res)} bonds -> {a.out}")


def cmd_bench(a):
    settle = date.fromisoformat(a.settle)
    print(json.dumps(run_benchmark(settle, load_holidays(a.holidays), load_curve(a.curve), n=a.n), indent=2))


def cmd_demo(a):
    settle = date.fromisoformat(a.settle)
    cal, curve = load_holidays(str(ROOT / "data/holidays.csv")), load_curve(str(ROOT / "data/sample_curve.csv"))
    rows = load_rows(str(ROOT / "data/sample_bonds.csv"))
    out_dir = ROOT / "out"
    out_dir.mkdir(exist_ok=True)
    print(f"== 1. Pricing sample book (settle {settle}) ==")
    res = price_batch(rows, settle, cal, curve)
    write_results(str(out_dir / "results.csv"), res)
    print(f"{'bond':<14}{'status':<7}{'accrued':>9}{'ytm %':>9}{'modDur':>8}{'curve clean':>13}{'rich/cheap':>12}")
    for r in res:
        if r["status"] == "OK":
            f = lambda k, w, p: f"{r[k]:{w}.{p}f}" if r[k] != "" else " " * (w - 1) + "-"
            ytm = f"{r['ytm'] * 100:9.4f}" if r["ytm"] != "" else "        -"
            print(f"{r['bond_id']:<14}{'OK':<7}{r['accrued']:>9.4f}{ytm}{f('modified', 8, 3)}"
                  f"{f('curve_clean', 13, 4)}{f('rich_cheap', 12, 4)}")
        else:
            print(f"{r['bond_id']:<14}ERROR  {r['error']}")
    print("\n== 2. Invariant self-check ==")
    roundtrip_check(res, rows, settle, cal)
    print("\n== 3. Price elasticity of demand (fit on synthetic order-flow) ==")
    prices = [98.0, 99.0, 100.0, 101.0, 102.0]
    qty = [1000 * (p / 100.0) ** -3.2 for p in prices]
    m = fit_demand(prices, qty)
    print(f"  fitted elasticity e = {m.elasticity:.4f} (true -3.2), R^2 = {m.r_squared:.6f}, "
          f"profit-max quote for unit cost 99.0 = {m.optimal_price(99.0):.4f}")
    print("\n== 4. Benchmark (20,000 synthetic bonds, fixed seed) ==")
    bench = run_benchmark(settle, cal, curve)
    (out_dir / "benchmark.json").write_text(json.dumps(bench, indent=2))
    print(json.dumps(bench, indent=2))
    print("\nOK - outputs in ./out/")


def main(argv=None):
    p = argparse.ArgumentParser(prog="bondengine")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, fn in (("price", cmd_price), ("bench", cmd_bench), ("demo", cmd_demo)):
        s = sub.add_parser(name)
        s.add_argument("--settle", default=DEFAULT_SETTLE)
        s.set_defaults(fn=fn)
        if name == "price":
            s.add_argument("--bonds", required=True)
            s.add_argument("--curve")
            s.add_argument("--holidays")
            s.add_argument("--out", default="out/results.csv")
            s.add_argument("--workers", type=int, default=1)
        if name == "bench":
            s.add_argument("--curve", default=str(ROOT / "data/sample_curve.csv"))
            s.add_argument("--holidays", default=str(ROOT / "data/holidays.csv"))
            s.add_argument("-n", type=int, default=20000)
    a = p.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
