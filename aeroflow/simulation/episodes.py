"""Build paired disruption instances from scheduled flights.

Flights, aircraft links and nominal capacity come from data. The disruption
(factor, start, duration) is an ASSUMED stress scenario, not a historical record.
"""
from __future__ import annotations

import numpy as np
import polars as pl

from .engine import SLOT, Instance

PRE_H = 3


def nominal_capacity(moves: np.ndarray, train: np.ndarray) -> np.ndarray:
    """Movements per hour: 97th percentile of realized hourly movements in training.

    A lower-bound proxy, since it covers reporting domestic carriers only."""
    m = moves[train]
    hourly = m[:-1] + m[1:]
    return np.maximum(np.array([np.quantile(x[x > 0], .97) if (x > 0).any() else 1. for x in hourly.T]), 2.)


def durations(mean_h: float, n: int, seed: int) -> np.ndarray:
    """Assumed lognormal disruption lengths in minutes, coefficient of variation 0.5."""
    s2 = np.log(1.25)
    return np.random.default_rng(seed).lognormal(np.log(mean_h * 60) - s2 / 2, np.sqrt(s2), n)


def build(df: pl.DataFrame, codes, nominal, airports_hit, start: np.datetime64, dur_min, factor, horizon_h,
          include_cancelled=False, ratio=None):
    """ratio, if given, is a [bin] share of nominal capacity per half hour from t0 for the first hub.

    include_cancelled keeps flights the airlines cancelled, so a replay starts from the full timetable."""
    t0 = start - np.timedelta64(PRE_H * 60, "m")
    t1 = start + np.timedelta64(int(horizon_h * 60 + 360), "m")
    w = df.filter((pl.col("sched_dep") >= t0.item()) & (pl.col("sched_dep") < t1.item())
                  & (include_cancelled | ~pl.col("cancelled"))).sort(["sched_dep", "carrier", "number", "origin"])
    ix = {c: i for i, c in enumerate(codes)}
    o = w["origin"].replace_strict(ix, default=-1).to_numpy()
    d = w["dest"].replace_strict(ix, default=-1).to_numpy()
    base = np.datetime64(t0, "m")
    sched = (w["sched_dep"].to_numpy().astype("datetime64[m]") - base).astype(float)
    dur = ((w["sched_arr"] - w["sched_dep"]).dt.total_seconds().to_numpy() / 60).astype(float)
    prev, last = np.full(len(sched), -1), {}
    for i, (tail, a, b) in enumerate(zip(w["tail"], w["origin"], w["dest"])):
        if not tail:
            continue
        p = last.get(tail)
        # Link only when the scheduled chain is physically consistent.
        if p and p[1] == a and sched[p[0]] + dur[p[0]] + 20 <= sched[i]:
            prev[i] = p[0]
        last[tail] = (i, b)
    S = int((PRE_H + horizon_h + 24) * 60 / SLOT)
    cap = np.repeat(nominal[:, None], S, 1)
    a0, a1 = int(PRE_H * 60 // SLOT), int(np.ceil((PRE_H * 60 + dur_min) / SLOT))
    hit = tuple(ix[c] for c in airports_hit)
    for a in hit:
        cap[a, a0:a1] *= factor
    if ratio is not None:
        r = np.repeat(ratio, 2)[:S]
        cap[hit[0], :len(r)] = nominal[hit[0]] * r
    ids = [f"{c}{n} {a}-{b}" for c, n, a, b in zip(w["carrier"], w["number"], w["origin"], w["dest"])]
    has = "est_pax" in w.columns
    pax = w["est_pax"].to_numpy() if has else None
    return Instance(o, d, sched, dur, prev, pax / pax.mean() if has else np.ones(len(sched)), cap, list(codes),
                    turn=30., disrupted=hit, d_start=PRE_H * 60., ids=ids, pax=pax,
                    cargo=w["est_cargo_lb"].to_numpy() if has else None)
