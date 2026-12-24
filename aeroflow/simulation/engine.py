"""Discrete-event simulation of an airport network with shared runway queues.

Time is in minutes. Each constrained airport serves departures and arrivals from
one runway resource whose rate follows a piecewise-constant capacity profile.
All random draws are attached to flights in advance, so every policy faces the
same disturbances (common random numbers).
"""
from __future__ import annotations

import heapq
from dataclasses import dataclass, field

import numpy as np

SLOT = 15.0
MAX_EXTRA = 24 * 60.0


@dataclass
class Instance:
    """Flights sorted by schedule. prev[i] is the index of the same aircraft's prior leg or -1."""
    origin: np.ndarray           # index into airports, -1 when unconstrained
    dest: np.ndarray
    sched: np.ndarray            # minutes from instance start
    dur: np.ndarray              # block minutes
    prev: np.ndarray
    weight: np.ndarray
    capacity: np.ndarray         # [airport, slot] movements per hour, true profile
    airports: list[str]
    turn: float = 35.0
    disrupted: tuple = ()
    d_start: float = 0.0
    ids: list = field(default_factory=list)
    pax: np.ndarray | None = None        # estimated passengers per flight
    cargo: np.ndarray | None = None      # estimated freight and mail, pounds

    def __post_init__(self):
        n = len(self.sched)
        self.next = np.full(n, -1)
        for i, p in enumerate(self.prev):
            if p >= 0:
                self.next[p] = i
        self.downstream = np.zeros(n, int)
        for i in np.argsort(-self.sched, kind="stable"):
            if self.next[i] >= 0:
                self.downstream[i] = 1 + self.downstream[self.next[i]]


@dataclass
class Draws:
    ready: np.ndarray            # exogenous pushback delay
    work: np.ndarray             # [flight, 2] service work, mean 1 movement


def draw(inst: Instance, seed: int, ready_sd=6.0, scv=.15) -> Draws:
    r = np.random.default_rng(seed)
    n = len(inst.sched)
    return Draws(np.maximum(0, r.normal(0, ready_sd, n)), r.gamma(1 / scv, scv, (n, 2)))


class Runway:
    def __init__(self, cap):
        self.cap = cap

    def finish(self, t: float, work: float) -> float | None:
        """Time at which `work` movements complete when service begins at t."""
        s = int(t // SLOT)
        last = len(self.cap) - 1
        while True:
            rate = self.cap[min(s, last)] / 60.0
            end = (s + 1) * SLOT
            if s >= last:
                return t + work / rate if rate > 0 else None
            if rate > 0 and t + work / rate <= end:
                return t + work / rate
            work -= rate * (end - t)
            t, s = end, s + 1

    def opens(self, t: float) -> float | None:
        s, last = int(t // SLOT), len(self.cap) - 1
        while self.cap[min(s, last)] <= 0:
            if s >= last:
                return None
            s += 1
            t = s * SLOT
        return t


def fcfs(inst, i, kind, asked):
    return (asked,)


def arrivals_first(inst, i, kind, asked):
    return (0 if kind == "arr" else 1, asked)


def greedy_downstream(inst, i, kind, asked):
    return (-inst.downstream[i], asked)


def _at_hub(inst, i, kind):
    return (inst.origin[i] if kind == "dep" else inst.dest[i]) in inst.disrupted


def arrivals_first_hub(inst, i, kind, asked):
    return arrivals_first(inst, i, kind, asked) if _at_hub(inst, i, kind) else (0, asked)


def greedy_hub(inst, i, kind, asked):
    return greedy_downstream(inst, i, kind, asked) if _at_hub(inst, i, kind) else (0, asked)


def head_start(inst, i, kind, asked):
    """Arrivals are treated as if they had asked 30 minutes earlier, so departures cannot starve."""
    return (asked - (30. if kind == "arr" else 0.),)


def adaptive(inst, i, kind, asked):
    """The arrivals' head start grows by three minutes for each aircraft already in line."""
    return (asked - (3. * len(inst.lines[inst.dest[i]]) if kind == "arr" else 0.),)


def simulate(inst: Instance, dr: Draws, discipline=fcfs, controller=None, log=False) -> dict:
    """Run to completion. controller(now, state) may return {'hold': {i: t}, 'cancel': [i]}."""
    n = len(inst.sched)
    A = len(inst.airports)
    way = [Runway(inst.capacity[a]) for a in range(A)]
    q = [[] for _ in range(A)]
    inst.lines = q
    busy = [False] * A
    hold = np.zeros(n)
    version = np.zeros(n, int)
    status = np.array(["scheduled"] * n, dtype="<U10")
    dep, arr, _plane = np.full(n, np.nan), np.full(n, np.nan), np.full(n, -np.inf)
    asked = np.full((n, 2), np.nan)
    wait = np.zeros((n, 2))
    ev, seq, events = [], 0, []
    horizon = float(inst.sched.max()) + MAX_EXTRA
    qlog = [[(0.0, 0)] for _ in range(A)]

    def push(t, kind, i, v=0):
        nonlocal seq
        seq += 1
        heapq.heappush(ev, (t, seq, kind, i, v))

    def note(t, kind, i, a):
        if log:
            events.append((round(float(t), 3), kind, int(i), int(a)))

    def ready_at(i):
        p = inst.prev[i]
        if p >= 0 and status[p] == "cancelled":
            return None
        if p >= 0 and np.isnan(arr[p]):
            return np.inf
        t = inst.sched[i] + dr.ready[i]
        if p >= 0:
            t = max(t, arr[p] + inst.turn)
        return max(t, hold[i])

    def schedule_ready(i, now):
        t = ready_at(i)
        if t is None:
            cancel(i, now)
        elif np.isfinite(t):
            version[i] += 1
            push(max(t, now), "ready", i, version[i])

    def cancel(i, now):
        while i >= 0 and status[i] in ("scheduled",):
            status[i] = "cancelled"
            version[i] += 1
            note(now, "cancelled", i, inst.origin[i])
            i = inst.next[i]

    def join(a, i, kind, t):
        k = 0 if kind == "dep" else 1
        asked[i, k] = t
        note(t, f"queue_{kind}", i, a)
        heapq.heappush(q[a], (discipline(inst, i, kind, t), i, kind))
        qlog[a].append((t, len(q[a])))
        serve(a, t)

    def serve(a, t):
        if busy[a] or not q[a]:
            return
        o = way[a].opens(t)
        if o is None:
            return
        busy[a] = True
        if o > t:
            push(o, "open", a)
            return
        _, i, kind = heapq.heappop(q[a])
        qlog[a].append((t, len(q[a])))
        k = 0 if kind == "dep" else 1
        wait[i, k] = t - asked[i, k]
        (depart if kind == "dep" else land)(i, t)
        end = way[a].finish(t, dr.work[i, k])
        if end is not None:
            push(end, "free", a)

    def depart(i, t):
        status[i] = "airborne"
        dep[i] = t
        note(t, "departed", i, inst.origin[i])
        push(t + inst.dur[i], "approach", i)

    def land(i, t):
        status[i] = "arrived"
        arr[i] = t
        note(t, "arrived", i, inst.dest[i])
        if inst.next[i] >= 0 and status[inst.next[i]] == "scheduled":
            schedule_ready(inst.next[i], t)

    for i in range(n):
        if inst.prev[i] < 0:
            schedule_ready(i, 0.0)
    if controller is not None:
        for t in controller.times:
            push(t, "plan", -1)
    while ev:
        t, _, kind, i, v = heapq.heappop(ev)
        if t > horizon:
            break
        if kind == "ready":
            if status[i] != "scheduled" or v != version[i]:
                continue
            status[i] = "queued"
            if inst.origin[i] >= 0:
                join(inst.origin[i], i, "dep", t)
            else:
                depart(i, t)
        elif kind == "approach":
            if inst.dest[i] >= 0:
                join(inst.dest[i], i, "arr", t)
            else:
                land(i, t)
        elif kind in ("free", "open"):
            busy[i] = False
            serve(i, t)
        elif kind == "plan":
            act = controller(t, {"status": status, "dep": dep, "arr": arr, "asked": asked})
            for j in act.get("cancel", ()):
                cancel(j, t)
            for j, h in act.get("hold", {}).items():
                if status[j] == "scheduled":
                    hold[j] = h
                    note(t, "hold", j, inst.origin[j])
                    schedule_ready(j, t)
    return {"dep": dep, "arr": arr, "status": status, "wait": wait, "qlog": qlog, "events": events,
            "asked": asked, "hold": hold}


def reference(inst: Instance, dr: Draws, nominal: np.ndarray) -> dict:
    """The same flights and random draws with no disruption, served first come, first served."""
    hold = inst.capacity
    inst.capacity = np.repeat(np.asarray(nominal, float)[:, None], hold.shape[1], 1)
    try:
        return simulate(inst, dr)
    finally:
        inst.capacity = hold


def queue_on(r: dict, a: int, grid: np.ndarray) -> np.ndarray:
    t, k = (np.array(x) for x in zip(*r["qlog"][a]))
    return k[np.searchsorted(t, grid, side="right") - 1]


def recovery_time(inst: Instance, r: dict, ref: dict, slack: int = 5) -> float:
    """Minutes from the disruption start until every disrupted airport's queue stays within
    `slack` aircraft of the undisrupted run. Zero means it never left that band."""
    grid = np.arange(inst.d_start, inst.sched.max() + 12 * 60, 5.0)
    out = 0.0
    for a in inst.disrupted:
        over = np.nonzero(queue_on(r, a, grid) > queue_on(ref, a, grid) + slack)[0]
        if len(over):
            out = max(out, grid[over[-1]] + 5 - inst.d_start)
    return float(out)


def kpis(inst: Instance, r: dict, ref: dict, cancel_min: float = 240.0, airborne: float = 2.0) -> dict:
    """cost_min = arrival delay + (airborne - 1) * airborne wait + cancel_min * cancellations.

    The airborne ratio and cancellation charge are ASSUMED and need sensitivity runs."""
    ok = r["status"] == "arrived"
    can = r["status"] == "cancelled"
    delay = np.maximum(0, r["arr"] - (inst.sched + inst.dur))
    w = r["wait"][ok].ravel()
    w = w[w > 0] if (w > 0).any() else np.zeros(1)
    peak = 0
    for a in inst.disrupted:
        ql = r["qlog"][a]
        peak = max(peak, max(k for _, k in ql))
    ref_delay = np.maximum(0, ref["arr"] - (inst.sched + inst.dur))
    base = float(np.nansum(ref_delay * inst.weight))
    tot = float((delay[ok] * inst.weight[ok]).sum())
    cc = float(cancel_min * inst.weight[can].sum())
    extra = {}
    if inst.pax is not None:
        late = np.where(ok, delay, 0)
        hit = can | (late >= 120)
        extra = {"pax_delay_h": float((late * inst.pax).sum() / 60), "pax_cancelled": float(inst.pax[can].sum()),
                 "pax_late2h": float(inst.pax[ok & (late >= 120)].sum()), "cargo_exposed_lb": float(inst.cargo[hit].sum())}
    return extra | {"flights": len(ok), "completed": int(ok.sum()), "cancelled": int(can.sum()),
            "unfinished": int((~ok & ~can).sum()), "delay_min": tot, "excess_delay_min": tot - base, "cost_min": tot + cc + (airborne - 1) * float(r["wait"][ok, 1] @ inst.weight[ok]),
            "mean_delay": float(delay[ok].mean()) if ok.any() else 0.0,
            "p95_delay": float(np.quantile(delay[ok], .95)) if ok.any() else 0.0,
            "queue_wait_min": float(r["wait"][ok].sum()), "p95_wait": float(np.quantile(w, .95)),
            "airborne_wait_min": float(r["wait"][ok, 1].sum()), "max_wait": float(w.max()),
            "peak_queue": int(peak), "recovery_min": recovery_time(inst, r, ref)}


def validate(inst: Instance, r: dict) -> list[str]:
    """Independent invariant checks. An empty list means the run is consistent."""
    bad = []
    ok = r["status"] == "arrived"
    if (r["wait"] < -1e-9).any():
        bad.append("negative wait")
    if (r["dep"][ok] < inst.sched[ok] - 1e-9).any():
        bad.append("departure before schedule")
    if (r["arr"][ok] - r["dep"][ok] < inst.dur[ok] - 1e-6).any():
        bad.append("impossible travel time")
    for i in np.nonzero(ok)[0]:
        p = inst.prev[i]
        if p >= 0 and not (ok[p] and r["dep"][i] >= r["arr"][p] + inst.turn - 1e-6):
            bad.append(f"rotation broken at {i}")
            break
    for a in range(len(inst.airports)):
        joins = (inst.origin == a) & ~np.isnan(r["asked"][:, 0])
        serves = (inst.origin == a) & ~np.isnan(r["dep"])
        ja = (inst.dest == a) & ~np.isnan(r["asked"][:, 1])
        sa = (inst.dest == a) & ~np.isnan(r["arr"])
        if joins.sum() + ja.sum() - serves.sum() - sa.sum() != r["qlog"][a][-1][1]:
            bad.append(f"flow not conserved at {inst.airports[a]}")
    return bad
