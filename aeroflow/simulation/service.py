"""Service-aware outcomes: what was flown, what was lost, and when each kind of backlog cleared.

A recovery time has a status. 0: the threshold was never crossed. 1: recovered. 2: still not recovered
when observation ended, so the time is a lower bound (right censored)."""
from __future__ import annotations

import numpy as np

from .engine import Instance, queue_on

STEP = 5.0


def settle(over: np.ndarray, grid: np.ndarray, start: float) -> tuple[float, int]:
    """Minutes until the condition holds for good, with its status."""
    k = np.nonzero(over)[0]
    if not len(k):
        return 0.0, 0
    return float(grid[k[-1]] + STEP - start), 2 if k[-1] == len(grid) - 1 else 1


def outstanding(inst: Instance, r: dict, airports, grid, lost: bool) -> np.ndarray:
    """Movements due by each time and not yet made. Includes flights held at their origin and flights waiting
    for a late aircraft. Cancelled flights leave the count, or stay in it for good when lost is true."""
    out = np.zeros(len(grid))
    gone = r["status"] == "cancelled"
    for end, due, done in ((inst.origin, inst.sched, r["dep"]), (inst.dest, inst.sched + inst.dur, r["arr"])):
        m = np.isin(end, airports) & (lost | ~gone)
        t = np.where(np.isfinite(done[m]), np.maximum(done[m], due[m]), np.inf)
        out += np.searchsorted(np.sort(due[m]), grid, side="right") - np.searchsorted(np.sort(t), grid, side="right")
    return out


def rolling_delay(inst, r, a, grid, width=60.0):
    t = np.concatenate([r["dep"][inst.origin == a], r["arr"][inst.dest == a]])
    late = np.concatenate([(r["dep"] - inst.sched)[inst.origin == a], (r["arr"] - inst.sched - inst.dur)[inst.dest == a]])
    ok = np.isfinite(t)
    t, late = t[ok], np.maximum(0, late[ok])
    k = np.argsort(t)
    t, c = t[k], np.r_[0, np.cumsum(late[k])]
    hi, lo = np.searchsorted(t, grid, side="right"), np.searchsorted(t, grid - width, side="right")
    return (c[hi] - c[lo]) / np.maximum(1, hi - lo)


def affected(inst: Instance, hours: float) -> np.ndarray:
    """Flights scheduled to use the disrupted runway from the disruption start through the planning horizon."""
    a, b = inst.d_start, inst.d_start + hours * 60
    out = np.zeros(len(inst.sched), bool)
    for end, due in ((inst.origin, inst.sched), (inst.dest, inst.sched + inst.dur)):
        out |= np.isin(end, inst.disrupted) & (due >= a) & (due < b)
    return out


def measure(inst: Instance, r: dict, ref: dict, hours: float) -> dict:
    ok, gone = r["status"] == "arrived", r["status"] == "cancelled"
    w, due = inst.weight, inst.sched + inst.dur
    late, base = np.maximum(0, r["arr"] - due), np.maximum(0, ref["arr"] - due)
    both = ok & (ref["status"] == "arrived")
    aff = affected(inst, hours)
    grid = np.arange(inst.d_start, inst.sched.max() + 12 * 60, STEP)
    hub, every = list(inst.disrupted), list(range(len(inst.airports)))
    lost = outstanding(inst, r, hub, grid, True) - outstanding(inst, ref, hub, grid, True)
    rec = {
        "hub_queue": settle(np.max([queue_on(r, a, grid) - queue_on(ref, a, grid) for a in hub], 0) > 5, grid, inst.d_start),
        "backlog": settle(outstanding(inst, r, hub, grid, False) > outstanding(inst, ref, hub, grid, False) + 5, grid, inst.d_start),
        "network": settle(outstanding(inst, r, every, grid, False) > outstanding(inst, ref, every, grid, False) + 25, grid, inst.d_start),
        "service": settle(lost > max(5, .02 * aff.sum()), grid, inst.d_start),
        "delay": settle(np.max([rolling_delay(inst, r, a, grid) - rolling_delay(inst, ref, a, grid) for a in hub], 0) > 15,
                        grid, inst.d_start)}
    q = r["wait"][ok].ravel()
    q = q[q > 0] if (q > 0).any() else np.zeros(1)
    pushed = np.where(inst.origin >= 0, r["asked"][:, 0], r["dep"])
    prev_in = np.where(inst.prev >= 0, r["arr"][inst.prev] + inst.turn, -np.inf)
    early = np.maximum(inst.sched, np.nan_to_num(prev_in, nan=-np.inf))
    held = np.where(r["hold"] > 0, np.maximum(0, np.minimum(pushed, r["hold"]) - early), 0)
    out = {"affected": int(aff.sum()), "cancelled_affected": int((gone & aff).sum()),
           # The three parts of the cost, so any other weights can be applied afterwards.
           "w_delay": float((late[ok] * w[ok]).sum()), "w_air": float(r["wait"][ok, 1] @ w[ok]), "w_cancel": float(w[gone].sum()),
           # Same flights in both runs, then the reference delay that vanished only because a flight was cancelled.
           "matched_excess_min": float((late - base)[both].sum()), "removed_ref_delay_min": float(np.nansum(base[~ok])),
           "late_flights_120": int((ok & (late >= 120)).sum()), "p99_wait": float(np.quantile(q, .99)),
           "max_delay": float(late[ok].max()) if ok.any() else 0.0,
           "hold_min": float(np.nansum(held[ok])),
           "peak_backlog": float(outstanding(inst, r, hub, grid, False).max())}
    if inst.cargo is not None:
        out["cargo_tonne_h"] = float((np.where(ok, late, 0) * inst.cargo).sum() / 60 / 2204.6)
        out["cargo_cancelled_t"] = float(inst.cargo[gone].sum() / 2204.6)
    for k, (m, s) in rec.items():
        out[f"rec_{k}_min"], out[f"rec_{k}_status"] = m, s
    return out
