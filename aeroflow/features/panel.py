"""Airport by half-hour panel.

Timestamps are bin starts t. State features use only events strictly before t.
Targets use events at or after t. Published schedules are treated as known in
advance. BTS has no cancellation announcement time, so a cancellation is treated
as known from its scheduled departure onward, which is conservative.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import polars as pl

BIN = 30  # minutes
CAP = 240.0  # delay cap in minutes for the regression target


@dataclass
class Panel:
    codes: list[str]
    times: np.ndarray            # [T] datetime64[m]
    state: np.ndarray            # [T, N, F] known at t
    names: list[str]
    sched_dep: np.ndarray        # [T, N] scheduled departures in bin t
    sched_arr: np.ndarray
    backlog: np.ndarray          # [T, N] flights past schedule and not departed at t
    delay_sum: np.ndarray        # [T, N] capped departure delay by scheduled bin
    delay_n: np.ndarray
    moves: np.ndarray            # [T, N] realized departures plus arrivals in bin
    od: np.ndarray               # [N, N] training-period flights origin to dest


def top_airports(df: pl.DataFrame, n: int, before) -> list[str]:
    d = df.filter(pl.col("sched_dep") < before)
    c = pl.concat([d.select(a="origin"), d.select(a="dest")]).group_by("a").len()
    return c.sort(["len", "a"], descending=[True, False])["a"].head(n).to_list()


def _roll(x: np.ndarray, k: int) -> np.ndarray:
    """Sum over the k bins before each t (excludes bin t)."""
    c = np.concatenate([np.zeros((1, x.shape[1])), np.cumsum(x, 0, dtype=np.float64)])
    i = np.arange(len(x))
    return (c[i] - c[np.maximum(i - k, 0)]).astype(np.float32)


def build(df: pl.DataFrame, codes: list[str], train_end: str) -> Panel:
    idx = {c: i for i, c in enumerate(codes)}
    t0 = df["sched_dep"].min().replace(hour=0, minute=0, second=0, microsecond=0)
    base = np.datetime64(t0, "m")
    last = np.datetime64(df["sched_dep"].max(), "m")
    T = int((last - base) / np.timedelta64(BIN, "m")) + 1
    N = len(codes)

    def col(name):
        return df[name].to_numpy().astype("datetime64[m]")

    def bins(name):
        v = col(name)
        b = np.floor((v - base).astype("float64") / BIN)
        b[np.isnat(v)] = -1
        return b.astype(np.int64)

    o = df["origin"].replace_strict(idx, default=-1).to_numpy()
    d = df["dest"].replace_strict(idx, default=-1).to_numpy()
    canc = df["cancelled"].to_numpy()
    sd, sa, ad, aa = (bins(c) for c in ("sched_dep", "sched_arr", "act_dep", "act_arr"))
    dd = np.nan_to_num(df["dep_delay"].to_numpy().astype(np.float64))
    da = np.nan_to_num(df["arr_delay"].to_numpy().astype(np.float64))
    taxi = np.nan_to_num(df["taxi_out"].to_numpy().astype(np.float64))

    def count(b, a, mask, w=None):
        m = mask & (a >= 0) & (b >= 0) & (b < T)
        return np.bincount(b[m] * N + a[m], None if w is None else w[m], T * N).reshape(T, N)

    allf = np.ones(len(o), bool)
    flown = ~canc & (ad >= 0)
    landed = aa >= 0
    sched_dep, sched_arr = count(sd, o, allf), count(sa, d, allf)
    dep, arr = count(ad, o, flown), count(aa, d, landed)
    dep_delay = count(ad, o, flown, np.clip(dd, 0, CAP))
    arr_delay = count(aa, d, landed, np.clip(da, 0, CAP))
    taxi_sum = count(ad, o, flown, taxi)
    cancels = count(sd, o, canc)
    # In the backlog at t when scheduled bin < t <= actual bin.
    late = flown & (ad > sd)
    diff = count(sd + 1, o, late) - count(ad + 1, o, late)
    backlog = np.cumsum(diff, 0).round().astype(np.float32)
    late_a = landed & (aa > sa)
    arr_back = np.cumsum(count(sa + 1, d, late_a) - count(aa + 1, d, late_a), 0)

    feats, names = [], []

    def add(n, x):
        names.append(n)
        feats.append(np.asarray(x, np.float32))

    for k, lab in ((2, "1h"), (6, "3h")):
        nd, na = _roll(dep, k), _roll(arr, k)
        add(f"dep_delay_{lab}", _roll(dep_delay, k) / np.maximum(nd, 1))
        add(f"arr_delay_{lab}", _roll(arr_delay, k) / np.maximum(na, 1))
        add(f"taxi_out_{lab}", _roll(taxi_sum, k) / np.maximum(nd, 1))
        add(f"cancel_{lab}", _roll(cancels, k))
        add(f"dep_{lab}", nd)
        add(f"arr_{lab}", na)
    add("backlog", backlog)
    add("backlog_arr", arr_back)
    lag = np.zeros_like(backlog)
    lag[2:] = backlog[:-2]
    add("backlog_change_1h", backlog - lag)
    add("dep_delay_24h", _roll(dep_delay, 48) / np.maximum(_roll(dep, 48), 1))

    times = base + np.arange(T) * np.timedelta64(BIN, "m")
    tr = (col("sched_dep") < np.datetime64(train_end)) & (o >= 0) & (d >= 0)
    od = np.bincount(o[tr] * N + d[tr], minlength=N * N).reshape(N, N).astype(np.float64)
    ok = flown
    return Panel(codes, times, np.stack(feats, -1), names, sched_dep.astype(np.float32),
                 sched_arr.astype(np.float32), backlog,
                 count(sd, o, ok, np.clip(dd, 0, CAP)), count(sd, o, ok),
                 (dep + arr).astype(np.float32), od)


def targets(p: Panel, h: int, train_mask: np.ndarray) -> dict:
    """Targets for the one-hour window starting h bins after t.

    delay: mean capped departure delay of flights scheduled in the window.
    congested: backlog at window end is at or above the airport's own training
    90th percentile (minimum 3 flights) among operating hours.
    """
    T, N = p.backlog.shape
    s = np.full((T, N), np.nan, np.float32)
    n = np.zeros((T, N), np.float32)
    q = np.full((T, N), np.nan, np.float32)
    m = T - h - 2
    if m > 0:
        n[:m] = p.delay_n[h:h + m] + p.delay_n[h + 1:h + 1 + m]
        tot = p.delay_sum[h:h + m] + p.delay_sum[h + 1:h + 1 + m]
        s[:m] = np.where(n[:m] >= 2, tot / np.maximum(n[:m], 1), np.nan)
        q[:m] = p.backlog[h + 2:h + 2 + m]
    active = n >= 2
    thr = np.array([max(3.0, np.quantile(q[train_mask & active[:, j], j], .9))
                    if (train_mask & active[:, j]).any() else 3.0 for j in range(N)], np.float32)
    # A label is usable only when its whole window lies in the same split as t.
    return {"delay": s, "congested": np.where(active, q >= thr, np.nan).astype(np.float32),
            "backlog": np.where(active, q, np.nan).astype(np.float32),
            "active": active, "threshold": thr}


def split_masks(times: np.ndarray, train_end: str, val_end: str, h: int) -> dict:
    end = times + np.timedelta64((h + 2) * BIN, "m")
    a, b = np.datetime64(train_end), np.datetime64(val_end)
    warm = times >= times[0] + np.timedelta64(24 * 60, "m")
    return {"train": warm & (end < a), "val": (times >= a) & (end < b), "test": times >= b}


def known_future(p: Panel, h: int) -> tuple[np.ndarray, list[str]]:
    """Schedule and calendar inputs for the target window, all known at t."""
    import zoneinfo

    from ..data import airports
    T, N = p.backlog.shape

    def ahead(x, k):
        out = np.zeros_like(x)
        out[:T - k] = x[k:]
        return out

    dep = ahead(p.sched_dep, h) + ahead(p.sched_dep, h + 1)
    arr = ahead(p.sched_arr, h) + ahead(p.sched_arr, h + 1)
    load = sum(ahead(p.sched_dep, k) + ahead(p.sched_arr, k) for k in range(h + 2))
    secs = (p.times + np.timedelta64(h * BIN, "m")).astype("datetime64[s]").astype(np.int64)
    # Offsets change at most hourly, so sample one per UTC day per airport zone.
    days, inv = np.unique(secs // 86400, return_inverse=True)
    import datetime as dt
    hour = np.zeros((T, N), np.float32)
    dow = np.zeros((T, N), np.float32)
    cache = {}
    for j, c in enumerate(p.codes):
        z = airports.info(c)["tz"]
        if z not in cache:
            zi = zoneinfo.ZoneInfo(z)
            off = np.array([dt.datetime.fromtimestamp(int(x) * 86400 + 43200, zi).utcoffset().total_seconds()
                            for x in days])
            loc = secs + off[inv].astype(np.int64)
            cache[z] = ((loc % 86400) / 3600, (loc // 86400 + 3) % 7)
        hour[:, j], dow[:, j] = cache[z]
    doy = ((p.times.astype("datetime64[D]") - p.times.astype("datetime64[Y]")).astype(np.int64)
           [:, None] * np.ones((1, N)))
    f = [dep, arr, load, np.sin(hour * np.pi / 12), np.cos(hour * np.pi / 12), hour, dow,
         np.sin(doy * 2 * np.pi / 365.25), np.cos(doy * 2 * np.pi / 365.25)]
    n = ["sched_dep_window", "sched_arr_window", "sched_load_until", "hour_sin", "hour_cos",
         "local_hour", "day_of_week", "year_sin", "year_cos"]
    return np.stack(f, -1).astype(np.float32), n
