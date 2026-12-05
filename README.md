# Yubi Challenge – Problem 1: High-Precision Bond Pricing Engine

Deterministic, dependency-free (Python 3.12 stdlib) bond pricing engine: term-sheet
conventions, day-counts, cash-flow schedules, yield/price solving, risk, zero-curve
valuation, and price-elasticity-of-demand modelling.

## One-command run (builds + runs end-to-end in well under 3 minutes)

```bash
make run
```

This builds the pinned Docker image and runs `python -m bondengine demo`, which:
1. prices the sample book (`data/sample_bonds.csv`) against `data/sample_curve.csv` and `data/holidays.csv`,
2. self-checks the round-trip invariant `price(yield(p)) == p`,
3. fits a price-elasticity model,
4. benchmarks 20,000 synthetic bonds (latency percentiles, throughput).

With `make local`, outputs land in `out/`. With Docker they stay inside the container.

No Docker? `make local`. Tests: `make test` (50 tests, ~1 s) or `make docker-test`.

## Execution flow

```
CSV term sheets ─► parse_bond ─► build_schedule (memoised) ─► build_plan(settle)
                                                                   │
  market clean price ─► yield_from_dirty (safeguarded Newton) ◄────┤
  zero curve ─────────► dirty_on_curve (pay-date discounting)      │
                                                                   ▼
                              risk_measures (Macaulay, modified, convexity, DV01)
                                                                   ▼
                       analyse() ─► price_batch (ordered, parallel-safe) ─► CSV
```

## Layout

```
src/bondengine/
  daycount.py   ACT/360, ACT/365F, ACT/ACT ISDA & ICMA, 30/360 US, 30E/360
  calendar.py   business days, Following / ModFollowing / Preceding, month arithmetic
  bond.py       Bond term sheet, schedule generation (stubs, EOM), accrued interest
  pricing.py    price<->yield, risk measures, Decimal quote rounding
  curve.py      zero curve + discounting of cash-flows on adjusted pay dates
  elasticity.py log-log demand fit, arc elasticity, profit-maximising quote
  engine.py     per-bond analytics + deterministic batch/parallel runner
  cli.py        `price`, `bench`, `demo`
tests/          50 unit / edge-case / invariant tests (unittest, no deps)
data/           sample bonds, curve, holidays
```

## Custom run

```bash
PYTHONPATH=src python3 -m bondengine price --bonds data/sample_bonds.csv \
    --curve data/sample_curve.csv --holidays data/holidays.csv --settle 2026-12-07 --workers 4
```

Input columns: `bond_id,issue,maturity,coupon,freq,daycount,bdc,market_clean`
(`coupon` is a decimal, `freq` ∈ {1,2,4,12}, `market_clean` optional).

## Conventions & assumptions

* Street-convention yield with periodic compounding at coupon frequency; clean = dirty − accrued.
* Accrual uses *unadjusted* dates; payment dates are business-day adjusted (used for curve discounting only).
* A coupon falling on the settlement date is not received (accrued = 0 that day).
* Yield domain: −f/2 … 1000 % p.a.; prices outside it are rejected as no-arbitrage violations.
* Per-row errors never abort a batch; they are reported in the `status`/`error` columns.
