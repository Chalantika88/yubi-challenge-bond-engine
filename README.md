# Bond Pricing Engine (Yubi Challenge, Problem 1)

Prices fixed-rate bonds from term sheets: cash-flow schedules, day counts, accrued interest,
price and yield, risk measures, zero-curve valuation and a price-elasticity model.
Python standard library only.

## Run it

```bash
make run          # build the Docker image and run the full demo
```

The demo prices the sample book, checks that `price(yield(p)) == p`, fits the elasticity model
and benchmarks 20,000 synthetic bonds. It writes `out/results.csv` and `out/benchmark.json`.

```bash
make local        # same demo without Docker (Python 3.12+)
make test         # 54 tests
make docker-test  # tests inside the pinned image
```

## Price your own file

```bash
PYTHONPATH=src python3 -m bondengine price --bonds data/sample_bonds.csv \
    --curve data/sample_curve.csv --holidays data/holidays.csv --settle 2026-12-07
```

| Column | Meaning |
|---|---|
| `bond_id` | identifier |
| `issue`, `maturity` | `YYYY-MM-DD` |
| `coupon` | decimal from 0 to 1 (`0.069` = 6.9%) |
| `freq` | 1, 2, 4 or 12 payments a year |
| `daycount` | `ACT/360`, `ACT/365F`, `ACT/ACT ISDA`, `ACT/ACT ICMA`, `30/360 US`, `30E/360` |
| `bdc` | `FOLLOWING`, `MODFOLLOWING`, `PRECEDING`, `NONE` |
| `market_clean` | optional, positive clean price |

A bad row is reported in the `status` and `error` columns; the rest of the batch still runs.

## How it works

```
term sheet -> schedule (cached) -> cash flows after settlement
    market price -> yield solver -> duration, convexity, DV01
    zero curve   -> curve price  -> rich/cheap against market
```

| File in `src/bondengine/` | Role |
|---|---|
| `daycount.py` | day-count conventions |
| `calendar.py` | holidays and business-day rolling |
| `bond.py` | term sheet, schedule, accrued interest |
| `pricing.py` | price, yield, risk |
| `curve.py` | zero curve discounting |
| `elasticity.py` | demand model |
| `engine.py` | single-bond and batch analysis |
| `cli.py` | `price`, `bench`, `demo` commands |

## Conventions and assumptions

* Yield uses street convention, compounded at the coupon frequency. Clean = dirty - accrued.
* Accrual uses unadjusted dates. Payment dates are business-day adjusted.
* A coupon due or paid on or before settlement is excluded. Accrued is 0 until the next period starts.
* A coupon whose period has ended is excluded even if its payment date is still ahead.
* Curve rates are continuously compounded, linearly interpolated and flat beyond the ends.
* Yields are solved between -f/2 and 1000% a year (f = coupon frequency).
* Irregular first periods are handled as short stubs only.