**Problem 1 – High-Precision Bond Pricing Engine**

**Candidate Name:** Chalantika Mondal

**Institution & Roll Identifier:** VIT Bhopal University | 23BHI10147

**GitHub Repository Link:** https://github.com/Chalantika88/yubi-challenge-bond-engine

**Target Commit Hash:** PASTE_COMMIT_HASH

## 1. Problem Definition
A desk needs consistent, fast prices for fixed-rate bonds. Small convention errors (day count, holiday roll, coupon entitlement) change the price, so the engine must be deterministic and testable. It also needs a view of how demand responds to the quoted price.

## 2. Solution Approach with use case
A desk analyst loads term sheets, a zero curve and holidays as CSV. For each bond the engine returns accrued interest, yield from the market price, duration, convexity, DV01, a curve price and a rich/cheap difference. Invalid rows return `ERROR` with a reason without stopping the batch. Separately, a demand model estimates price elasticity from quote and quantity data.

## 3. User Interface Design
A command line with three commands (`price`, `bench`, `demo`) and CSV input and output. The work is batch processing, so there is no GUI.

## 4. System Architecture & Technical Approach
* **Schedules** are generated backward from maturity, which avoids date drift, with an end-of-month rule and short first stubs. They are cached.
* **Pricing:** `P = sum CF_j (1+y/f)^-(w+j)`, where `w` is the fraction of the current period remaining.
* **Yield solver:** Newton's method inside a bracket, falling back to bisection when a step leaves it.
* **Curve:** continuous zero rates, linear interpolation, discounting on adjusted payment dates.
* **Elasticity:** `Q = A P^e`, fitted by least squares on logarithms. For `e < -1` and unit cost `c`, the profit-maximising price is `c e/(1+e)`.
* **Batches** can run in parallel processes, returning results in input order.

## 5. Invariants, Concurrency & Edge Conditions
Tested invariants:
* Price to yield to price round-trips.
* Price falls as yield rises; convexity and DV01 are positive.
* Dirty = clean + accrued.
* A par bond prices at 100 on a coupon date; a zero-coupon bond matches its closed form.
* Duration and convexity match finite differences.
* Parallel and serial results are identical.

Edge cases: leap years, month ends, short stubs, holiday rolls, coupons paid early, zero coupons, negative yields, century-long bonds, matured bonds and malformed input.

## 6. Empirical Benchmarks & Performance Metrics
20,000 random bonds (fixed seed, all 6 day-counts, 4 frequencies, maturities up to ~25y). Environment: Linux laptop, 16 logical CPUs, Python 3.14.4 (`make local`).

| Metric | Value |
|---|---|
| Latency p50 / p95 / p99 (cold cache, per bond) | 356 / 2,002 / 4,004 µs |
| Throughput, single process, cold schedule cache | 1,407 bonds/s |
| Throughput, single process, warm schedule cache | 3,006 bonds/s |
| Throughput, 8 worker processes | 4,611 bonds/s |
| Parallel output identical to serial | Yes |

Assumptions: settlement 2026-12-07, synthetic market prices uniform in 70–125. 5 of 20,000 were correctly rejected as unsolvable (price higher than any allowed yield can produce).

## 7. Trade-Off Analysis & Scalability Limits
* **Standard library only:** easy to reproduce and read, but likely slower than vectorised or compiled code (not measured).
* **Floats, not exact decimals:** faster, with possible last-bit differences across platforms.
* **Schedule cache:** uses memory to avoid rebuilding schedules.
* **At 10x load:** the expected limits are per-cash-flow Python arithmetic, process start-up and separate worker caches. Next steps would be a compiled pricing loop and sharding.
* **Elasticity limits:** the demonstration uses synthetic data with a known answer, so it checks the fitting code, not real market behaviour. The model ignores competitor prices and market yields, which can give unrealistic quotes (144 for unit cost 99 in the demo).
* **Entitlement simplification:** no explicit ex-coupon period is modelled.

## 8. AI Assistance Audit Log
Tools: Claude (Anthropic) for code, tests, code review and this report; VS Code, Docker and Python `unittest`. I ran the tests, benchmark and Docker build myself.

AI errors found and fixed:
1. The first benchmark showed a false parallel speed-up caused by a warm cache. Fix: clear the cache and report cold and warm results separately.
2. A generated day-count test used an empty reference period and failed. Fix: supply a real period.
3. Curve pricing counted a coupon already paid under `PRECEDING`; an AI code review found it. Fix: exclude paid coupons from yield and curve pricing, with a regression test.