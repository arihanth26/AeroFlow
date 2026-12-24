"""Synthetic BTS-shaped flights. TEST FIXTURE ONLY, never a research result."""
from __future__ import annotations

import datetime as dt

import numpy as np
import polars as pl

from . import airports, bts

CODES = ["ATL", "ORD", "DFW", "DEN", "LAX", "JFK", "SEA", "MIA"]


def raw(cfg: dict) -> pl.DataFrame:
    rng = np.random.default_rng(cfg["seed"])
    codes = CODES[: cfg["data"]["n_airports"]]
    y0, m0 = cfg["data"]["start"]
    y1, m1 = cfg["data"]["end"]
    d0 = dt.date(y0, m0, 1)
    days = (dt.date(y1 + m1 // 12, m1 % 12 + 1, 1) - d0).days
    rows = []
    for day in range(days):
        date = (d0 + dt.timedelta(day)).isoformat()
        shock = {c: rng.gamma(1.2, 9) for c in codes}
        for tail in range(12 * len(codes)):
            at, t, late = codes[tail % len(codes)], 300 + int(rng.integers(0, 120)), 0.0
            for leg in range(4):
                to = codes[int(rng.integers(len(codes)))]
                if to == at:
                    continue
                a, b = airports.info(at), airports.info(to)
                km = 111 * np.hypot(a["lat"] - b["lat"], (a["lon"] - b["lon"]) * .78)
                block = float(round(35 + km / 12.5))
                if t >= 1430:
                    break
                cancel = rng.random() < .015
                delay = max(-8.0, late + rng.normal(shock[at] - 8, 9))
                arr = delay + rng.normal(-3, 6)
                rows.append((date, "ZZ", f"N{tail:03d}ZZ", str(1000 + tail * 5 + leg), at, to,
                             f"{t // 60:02d}{t % 60:02d}", None if cancel else round(delay), 15.0, 6.0,
                             None if cancel else round(arr), float(cancel), "A" if cancel else None,
                             0.0, block, block, float(km * .62)))
                late = 0.0 if cancel else max(0.0, arr - 15)
                t += int(block) + 50      # approximate: fixture ignores zone changes here
                at = to
    return pl.DataFrame(rows, schema=bts.COLS, orient="row", strict=False)


def load(cfg):
    df, q = bts.clean(raw(cfg))
    return df, [{"month": "SYNTHETIC FIXTURE", **q}]
