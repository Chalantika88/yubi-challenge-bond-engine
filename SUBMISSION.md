**Problem 1 – High-Precision Bond Pricing Engine**

**Candidate Name:** Chalantika Mondal

**Institution & Roll Identifier:** VIT Bhopal University | 23BHI10147

**GitHub Repository Link:** https://github.com/Chalantika88/yubi-challenge-bond-engine

**Target Commit Hash:** b72d723e2aae23dd337b96d316a512ddf4ac359b

## 1. Problem Definition
Price fixed-income instruments deterministically and fast from term sheets and market data: cash-flow schedules, day-count fractions, accrued interest, price↔yield, risk, curve valuation, and price elasticity of demand for quoting.

## 2. Solution Approach with use case
A desk analyst:
1. Loads a CSV of term sheets (+ optional market clean prices), a zero curve and a holiday list.
2. Runs `make run`; each bond gets accrued, yield, Macaulay/modified duration, convexity, DV01, curve price and a rich/cheap signal.
3. Bad rows return `ERROR` with a reason; the batch never aborts.
4. Fits demand from quote/quantity history to get elasticity and a profit-maximising quote.

Trade-offs: stdlib-only (zero dependency drift, reproducible) over NumPy speed; floats throughout; safeguarded Newton over plain Newton (guaranteed convergence).

## 3. User Interface Design
CLI (`price`, `bench`, `demo`) with CSV in/out; no GUI, since the workload is batch.

## 4. System Architecture & Technical Approach
Street convention: `P = Σ CF_j (1+y/f)^-(w+j)`, `w = days(settle,next coupon)/days(reference period)`; clean = dirty − accrued. ICMA/30-360 accrual is `measure(start,d)/(measure(ref)·f)`, so a regular period is exactly `1/f` even around end-of-February. Schedules are generated backward from maturity (no date drift, EOM rule, first-period stubs) and memoised with `lru_cache`. A `Plan` precomputes exponents and amounts so root-finding is a tight loop. The yield solver keeps a bracket and falls back to bisection if Newton leaves it. Curve valuation uses continuous zero rates, linear interpolation, flat extrapolation, discounting on adjusted pay dates. Elasticity: constant-elasticity demand `Q=A·P^e`, fitted by log-log OLS; optimal quote `P*=c·e/(1+e)` for `e<−1`. Batches parallelise over ordered chunks with `ProcessPoolExecutor.map`.

## 5. Invariants, Concurrency & Edge Conditions
Invariants (tested):
* `price(yield(p)) = p` to 1e-9 on random books.
* Price strictly decreasing in yield; convexity and DV01 > 0.
* Dirty = clean + accrued; accrued = 0 on coupon dates.
* Par bond prices at 100 on coupon dates; zero-coupon matches closed form; Macaulay duration of a zero equals its maturity.
* Parallel output is bit-identical to serial.
* Analytic duration/convexity match finite differences.

Edge cases: leap years, end-of-month schedules, first-period stubs, holiday/weekend rolls, zero coupons, negative yields, settlement on coupon/at maturity/before issue, unsolvable prices, malformed rows.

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
* Memory vs speed: schedule cache (≤65k entries) trades RAM for ~2× throughput.
* Flexibility vs speed: pure Python is readable and testable but expected to be far slower than vectorised or compiled code (not measured here).
* At 10× scale the bottleneck is Python date arithmetic and `pow` per cash-flow, not I/O. Parallel speed-up (~3.3× on 8 workers) is limited by process start-up, data passing, and per-worker cold caches. Remediation: NumPy/Rust kernel for the plan loop, precomputed schedules shared across workers, sharding by bond ID.
* Floats can differ in the last bits across platforms; the pinned image prevents that. Exact-decimal parity would need `Decimal`.

* Known issue: with `PRECEDING`, settling after an early coupon payment but before the unadjusted coupon date still counts that coupon.

## 8. AI Assistance Audit Log
Tools: Claude (Anthropic) for scaffolding code, tests and this report; VS Code, Docker and Python `unittest`. I ran the tests, the benchmark and the Docker build myself.

AI errors found and fixed:
1. The first benchmark showed a ~3× "parallel" speed-up on a single-CPU machine. The second run was only benefiting from the warm schedule cache. Fix: clear the cache before timing, report cold and warm throughput separately, and print parallel numbers only when more than one CPU exists.
2. A generated zero-length day-count test passed a degenerate reference period and raised `ValueError`. Fix: supply a real reference period in the test.