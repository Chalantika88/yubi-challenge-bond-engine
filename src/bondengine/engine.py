"""Batch pricing engine: parsing, per-bond analytics, deterministic parallel batches."""
from __future__ import annotations

import csv
from concurrent.futures import ProcessPoolExecutor
from datetime import date

from .bond import Bond
from .calendar import BDC, Calendar
from .curve import ZeroCurve, dirty_on_curve
from .daycount import DayCount
from .pricing import (build_plan, clean_from_yield, dirty_from_yield, risk_measures,
                      yield_from_dirty)

OUT_FIELDS = ["bond_id", "status", "accrued", "market_clean", "market_dirty", "ytm",
              "macaulay", "modified", "convexity", "dv01",
              "curve_clean", "curve_dirty", "curve_ytm", "rich_cheap", "error"]


def _d(v) -> date:
    return v if isinstance(v, date) else date.fromisoformat(str(v).strip())


def load_holidays(path: str | None) -> Calendar:
    if not path:
        return Calendar()
    with open(path, newline="") as fh:
        return Calendar(frozenset(_d(r["date"]) for r in csv.DictReader(fh)))


def load_rows(path: str) -> list[dict]:
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def parse_bond(row: dict) -> tuple[Bond, float | None]:
    bond = Bond(
        bond_id=str(row["bond_id"]).strip(),
        issue=_d(row["issue"]), maturity=_d(row["maturity"]),
        coupon=float(row["coupon"]), freq=int(row["freq"]),
        daycount=DayCount.parse(str(row["daycount"])), bdc=BDC.parse(str(row["bdc"])),
    )
    mp = row.get("market_clean")
    return bond, (float(mp) if mp not in (None, "") else None)


def analyse(row: dict, settle: date, cal: Calendar, curve: ZeroCurve | None) -> dict:
    out = {k: "" for k in OUT_FIELDS}
    out["bond_id"] = str(row.get("bond_id", "?"))
    try:
        bond, mkt = parse_bond(row)
        plan = build_plan(bond, settle, cal)
        out["accrued"] = plan.accrued
        y = None
        if mkt is not None:
            dirty = mkt + plan.accrued
            y = yield_from_dirty(plan, dirty)
            out.update(market_clean=mkt, market_dirty=dirty, ytm=y)
        if curve is not None:
            cd = dirty_on_curve(bond, settle, cal, curve)
            out.update(curve_dirty=cd, curve_clean=cd - plan.accrued)
            cy = yield_from_dirty(plan, cd)
            out["curve_ytm"] = cy
            if y is None:
                y = cy
            if mkt is not None:
                out["rich_cheap"] = (cd - plan.accrued) - mkt   # >0 => market price is cheap
        if y is not None:
            r = risk_measures(plan, y)
            out.update(macaulay=r.macaulay, modified=r.modified,
                       convexity=r.convexity, dv01=r.dv01)
        out["status"] = "OK"
    except Exception as exc:          # one bad row must never poison a batch
        out["status"] = "ERROR"
        out["error"] = f"{type(exc).__name__}: {exc}"
    return out


def _chunk_worker(args):
    rows, settle, cal, curve = args
    return [analyse(r, settle, cal, curve) for r in rows]


def price_batch(rows: list[dict], settle: date, cal: Calendar, curve: ZeroCurve | None,
                workers: int = 1, chunk: int = 2000) -> list[dict]:
    """Results are returned in input order regardless of `workers` (deterministic)."""
    if workers <= 1 or len(rows) <= chunk:
        return _chunk_worker((rows, settle, cal, curve))
    chunks = [(rows[i:i + chunk], settle, cal, curve) for i in range(0, len(rows), chunk)]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        parts = list(pool.map(_chunk_worker, chunks))      # map preserves order
    return [r for part in parts for r in part]


def write_results(path: str, results: list[dict]) -> None:
    def fmt(v):
        return f"{v:.10f}" if isinstance(v, float) else v
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=OUT_FIELDS)
        w.writeheader()
        for r in results:
            w.writerow({k: fmt(v) for k, v in r.items()})
