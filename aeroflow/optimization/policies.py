"""Recovery controllers. A controller sees only the past, plus a capacity forecast."""
from __future__ import annotations

import numpy as np

from ..simulation.engine import SLOT, Instance, arrivals_first, fcfs, greedy_downstream
from . import recovery


class CapacityForecast:
    """Capacity scenarios given the current observation.

    none         nominal capacity returns immediately
    persistence  current capacity lasts for the whole planning window
    historical   disruption ends after the mean residual duration
    scenarios    residual durations sampled from the duration history
    oracle       the true profile, a perfect-information benchmark only
    """

    def __init__(self, kind, inst: Instance, nominal, durations, n=12, seed=0):
        self.kind, self.inst, self.nominal = kind, inst, nominal
        self.durations, self.n = np.asarray(durations, float), n
        self.rng = np.random.default_rng(seed)

    def __call__(self, now: float, T: int) -> tuple[np.ndarray, np.ndarray]:
        s0 = int(now // SLOT)
        true = self.inst.capacity
        ix = np.minimum(s0 + np.arange(T), true.shape[1] - 1)
        A = true.shape[0]
        if self.kind == "oracle":
            return true[:, ix][None], np.ones(1)
        base = np.repeat(self.nominal[:, None], T, 1)
        cur = true[:, min(s0, true.shape[1] - 1)]
        down = cur < self.nominal - 1e-9
        if self.kind == "none" or not down.any():
            return base[None], np.ones(1)
        if self.kind == "persistence":
            return np.where(down[:, None], cur[:, None], base)[None], np.ones(1)
        left = self.durations - (now - self.inst.d_start)
        left = left[left > 0] if (left > 0).any() else np.array([SLOT * 2])
        ends = [left.mean()] if self.kind == "historical" else self.rng.choice(left, self.n)
        out = np.empty((len(ends), A, T))
        t = (np.arange(T) + .5) * SLOT
        for k, e in enumerate(ends):
            out[k] = np.where(down[:, None] & (t < e)[None], cur[:, None], base)
        return out, np.full(len(ends), 1 / len(ends))


class RatioForecast:
    """Capacity from a model's forecast of the ratio to nominal, made with what was known at that moment.

    pred: [bin, lead] for the hub, where bin 0 is the instance start. Beyond the last lead capacity is nominal.
    errors: optional [scenario, lead] forecast errors from validation, added to form capacity scenarios."""

    def __init__(self, inst, nominal, pred, errors=None):
        self.inst, self.nominal, self.pred, self.errors = inst, nominal, pred, errors

    def __call__(self, now, T):
        base = np.repeat(self.nominal[:, None], T, 1)
        b = min(int(now // 30), len(self.pred) - 1)
        r = self.pred[b]
        if not np.isfinite(r).all():
            return base[None], np.ones(1)
        path = r[None] if self.errors is None else np.clip(r[None] + self.errors, .1, 1)
        s = np.repeat(path, 2, 1)[:, :T]
        out = np.repeat(base[None], len(s), 0)
        out[:, self.inst.disrupted[0], :s.shape[1]] *= s
        return out, np.full(len(s), 1 / len(s))


class MilpController:
    def __init__(self, inst, forecast, times, beta=0., time_limit=60., T=48, weight=None, scope=None, tail=False,
                 budget=None, **costs):
        """costs may set cancel_cost, queue_cost, quad, window and alpha of the MILP.

        scope: airports whose runway the plan models, the disrupted ones by default.
        tail: charge a cancellation for the later legs it grounds outside the window.
        budget: most flights this controller may cancel over the whole episode, later legs included."""
        self.costs, self.tail, self.budget = costs, tail, budget
        self.scope = list(inst.disrupted) if scope is None else list(scope)
        self.weight = inst.weight if weight is None else weight
        self.inst, self.forecast, self.times, self.beta = inst, forecast, times, beta
        self.time_limit, self.T = time_limit, T
        self.solves, self.plans = [], []

    def problem(self, now, st):
        """The MILP inputs for the current state, or None when no flight can be changed."""
        I, T = self.inst, self.T
        s0 = int(now // SLOT)
        A = len(I.airports)
        dis = self.scope
        amap = np.full(A + 1, -1)          # last entry serves index -1
        amap[dis] = np.arange(len(dis))
        o, d = amap[I.origin], amap[I.dest]
        ds = np.maximum(1, np.round(I.dur / SLOT)).astype(int)
        # Slots are floors of real times, so the largest whole-slot gap is a valid lower bound.
        gap = np.maximum(1, np.floor((I.dur + I.turn) / SLOT)).astype(int)
        open_ = st["status"] == "scheduled"
        near = I.sched < now + T * SLOT - 8 * SLOT
        touch = open_ & near & ((o >= 0) | (d >= 0))
        # Include later legs of the same aircraft so propagation is priced.
        sel = set(np.nonzero(touch)[0].tolist())
        for f in list(sel):
            g = I.next[f]
            while g >= 0 and open_[g] and near[g]:
                sel.add(int(g))
                g = I.next[g]
        flights = sorted(sel)
        if not flights:
            return None
        fixed, q0 = np.zeros((len(dis), T)), np.zeros(len(dis))
        first = {}
        for f in np.nonzero(st["status"] == "queued")[0]:
            if o[f] >= 0:
                q0[o[f]] += 1
            k = ds[f]
            if d[f] >= 0 and k < T:
                fixed[d[f], k] += 1
        for f in np.nonzero(st["status"] == "airborne")[0]:
            if d[f] >= 0:
                eta = st["dep"][f] + I.dur[f]
                if eta <= now:
                    q0[d[f]] += 1
                elif int(eta // SLOT) - s0 < T:
                    fixed[d[f], int(eta // SLOT) - s0] += 1
        for f in flights:                  # sorted by schedule, so prior legs come first
            e = max(now, I.sched[f])
            p = I.prev[f]
            if p >= 0:
                if st["status"][p] == "arrived":
                    e = max(e, st["arr"][p] + I.turn)
                elif st["status"][p] == "airborne":
                    e = max(e, st["dep"][p] + I.dur[p] + I.turn)
                elif st["status"][p] == "queued":
                    e = max(e, now + I.dur[p] + I.turn)
                elif p in first:
                    e = max(e, now + (first[p] + gap[p]) * SLOT)
            first[f] = min(T - 1, int(max(0, (e - s0 * SLOT) // SLOT)))
        cap, prob = self.forecast(now, T)
        cap = cap[:, dis] * SLOT / 60
        rel = I.sched - s0 * SLOT
        extra = {}
        if self.tail or self.budget is not None:
            lost, count = self.weight.astype(float).copy(), np.ones(len(o))
            for f in flights:
                g = I.next[f]
                while g >= 0 and g not in sel:
                    count[f] += 1
                    if self.tail:
                        lost[f] += self.weight[g]
                    g = I.next[g]
            extra = {"lost": lost, "count": count}
            if self.budget is not None:
                extra["budget"] = max(0, self.budget - int((st["status"] == "cancelled").sum()))
        return {"flights": flights, "first": first, "sched": rel, "L_next": gap, "nxt": I.next, "o": o, "d": d, "dur_slots": ds,
                    "weight": self.weight, "cap": cap, "prob": prob, "fixed": fixed, "q0": q0} | extra

    def __call__(self, now, st) -> dict:
        prob_in = self.problem(now, st)
        if prob_in is None:
            return {}
        flights, first, prob, s0 = prob_in["flights"], prob_in["first"], prob_in["prob"], int(now // SLOT)
        plan = recovery.solve(**prob_in, beta=self.beta, time_limit=self.time_limit, **self.costs)
        self.solves.append({"now": now, "scenarios": len(prob), "flights": len(flights), **plan.info})
        if not plan.info["incumbent"]:
            return {}
        # A flight in its earliest slot is not held at all, so slot rounding never adds delay.
        # Cancellations are irreversible, so commit only those due before the next replan.
        later = [t for t in self.times if t > now]
        firm = [f for f in plan.cancel if not later or s0 * SLOT + first[f] * SLOT < later[0]]
        if self.budget is not None:        # the limit is strict: flights beyond it stay in the timetable
            left, keep = prob_in["budget"], []
            for f in firm:
                if prob_in["count"][f] <= left:
                    keep.append(f)
                    left -= prob_in["count"][f]
            firm = keep
        act = {"hold": {f: (s0 + k) * SLOT if k > first[f] else 0. for f, k in plan.slot.items()}, "cancel": firm}
        self.plans.append({"now": now, "hold": act["hold"], "cancel": act["cancel"]})
        return act


class RationBySchedule:
    """Ground delay program: flights touching the disrupted airport get slots in schedule order."""

    def __init__(self, inst, forecast, times, T=48):
        self.inst, self.forecast, self.times, self.T = inst, forecast, times, T
        self.solves = []

    def __call__(self, now, st):
        I, s0, hold = self.inst, int(now // SLOT), {}
        cap, prob = self.forecast(now, self.T)
        for a in I.disrupted:
            room = np.cumsum(np.tensordot(prob, cap[:, a], 1) * SLOT / 60)
            used = int(((st["status"] == "queued") & (I.origin == a)).sum())
            rows = []
            for i in np.nonzero((I.origin == a) | (I.dest == a))[0]:
                arr = I.dest[i] == a
                if st["status"][i] == "airborne" and arr:
                    rows.append((st["dep"][i] + I.dur[i], i, None))
                elif st["status"][i] == "scheduled":
                    rows.append((I.sched[i] + (I.dur[i] if arr else 0), i, arr))
            for t, i, arr in sorted(rows, key=lambda r: r[:2]):
                # Capacity is perishable, so slots before a flight's own time are gone.
                own = int(max(0, (t - s0 * SLOT) // SLOT))
                used = max(used, float(room[min(own, self.T) - 1]) if own else 0) + 1
                k = int(np.searchsorted(room, used))
                if arr is None or k >= self.T:
                    continue
                slot = (s0 + k) * SLOT - (I.dur[i] if arr else 0)
                hold[int(i)] = max(I.sched[i], slot)
        return {"hold": hold}


def make(name, inst, nominal, durations, rc, seed=0):
    """Return (discipline, controller) for a named policy."""
    step = rc["replan_every_bins"] * 30.
    end = inst.d_start + rc["horizon_h"] * 60
    roll = list(np.arange(inst.d_start, end, step))
    lim = rc["time_limit_s"]

    def fc(kind):
        return CapacityForecast(kind, inst, nominal, durations, rc["n_scenarios"], seed)

    return {
        "original_fcfs": lambda: (fcfs, None),
        "arrivals_first": lambda: (arrivals_first, None),
        "greedy_downstream": lambda: (greedy_downstream, None),
        "ration_by_schedule": lambda: (fcfs, RationBySchedule(inst, fc("historical"), roll)),
        "milp_once": lambda: (fcfs, MilpController(inst, fc("historical"), roll[:1], time_limit=lim)),
        "milp_no_forecast": lambda: (fcfs, MilpController(inst, fc("none"), roll, time_limit=lim)),
        "milp_persistence": lambda: (fcfs, MilpController(inst, fc("persistence"), roll, time_limit=lim)),
        "milp_historical": lambda: (fcfs, MilpController(inst, fc("historical"), roll, time_limit=lim)),
        "milp_stochastic": lambda: (fcfs, MilpController(inst, fc("scenarios"), roll, time_limit=lim)),
        "milp_cvar": lambda: (fcfs, MilpController(inst, fc("scenarios"), roll, beta=.5, time_limit=lim)),
        "milp_oracle": lambda: (fcfs, MilpController(inst, fc("oracle"), roll, time_limit=lim)),
    }[name]()


POLICIES = ["original_fcfs", "arrivals_first", "greedy_downstream", "ration_by_schedule", "milp_once",
            "milp_no_forecast", "milp_persistence", "milp_historical", "milp_stochastic", "milp_cvar", "milp_oracle"]
