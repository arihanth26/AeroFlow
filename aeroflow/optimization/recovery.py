"""Recovery MILP: ground holding, cancellation and shared runway capacity.

Sets      flights f, slots t (15 min), scenarios s, constrained airports a
Variables x[f,t] in {0,1}  flight f departs in slot t
          q[s,a,t] >= 0    aircraft queued at a after slot t in scenario s
          eta, xi[s] >= 0  CVaR auxiliaries
Minimize  sum_f w_f [ sum_t D(t - sched_f) x[f,t] + C (1 - sum_t x[f,t]) ]
          + (1 - beta) E_s[Q_s] + beta CVaR_alpha(Q_s),  Q_s = c_q * sum q[s,a,t]
Subject   sum_t x[f,t] <= 1                                    (one slot or cancel)
          sum_{u<=t} x[g,u] <= sum_{u<=t-L} x[f,u]             (rotation f then g)
          q[s,a,t] >= q[s,a,t-1] + movements(a,t;x) - cap[s,a,t]
          xi[s] >= Q_s - eta
D(d) = d + d^2/480 minutes, mildly convex so long delays are not concentrated.
c_q is 1.5 per queued minute: the pooled queue mixes departures (1) and airborne arrivals (2).
The queue is recourse: x is chosen before the capacity scenario is known.

The solver sees the objective without its constant, C sum_f w_f, the cost of cancelling everything.
Its own relative gap therefore divides by a different number than the plan cost shown to people. Both
are kept: "solver_gap" is what the solver reports and tests against its tolerance, and "gap" is
|objective - bound| / |objective| with the constant included in both. The two can differ widely.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
from scipy import sparse
from scipy.optimize import Bounds, LinearConstraint, milp

SLOT = 15.0


@dataclass
class Plan:
    slot: dict                   # flight -> departure slot
    cancel: list
    info: dict


TERMINATION = {0: "reached_tolerance", 1: "limit_reached", 2: "infeasible", 3: "unbounded"}


def finite(x):
    """A finite float, or None when the solver has no value to give. Never zero by default."""
    return None if x is None or not np.isfinite(x) else float(x)


def relative_gap(objective, bound, tol=1e-6):
    """Relative gap of a minimization from an objective and lower bound on the same scale.

    None when either value is missing, when the bound lies above the objective by more than rounding, or
    when the objective is zero and the bound is not, because the ratio is then undefined."""
    objective, bound = finite(objective), finite(bound)
    if objective is None or bound is None:
        return None
    diff, near = objective - bound, tol * max(1., abs(objective))
    if diff < -near:
        return None
    if diff <= 0 or (abs(objective) <= tol and diff <= tol):
        return 0.0
    return None if abs(objective) <= tol else diff / abs(objective)


def delay_cost(d, quad=1 / 480.0):
    return d + quad * d * d


def solve(flights, first, sched, L_next, nxt, o, d, dur_slots, weight, cap, prob, fixed, q0,
          window=16, cancel_cost=240., queue_cost=1.5 * SLOT, beta=0., alpha=.9, time_limit=60., gap=.01,
          quad=1 / 480.0, lost=None, count=None, budget=None) -> Plan:
    """cap: [S, A, T] movements per slot. fixed: [A, T] committed movements. first: earliest slot.

    quad sets the convex part of the delay cost. The evaluation is linear, so quad=0 aligns the two.
    lost[f] is the weight lost when f is cancelled, including later legs of the aircraft that the window
    leaves out. count[f] is the matching number of flights. budget caps the flights cancelled in this plan;
    a very expensive slack keeps the model feasible and is reported as budget_violation.
    nxt maps flight to its next leg, L_next to the minimum slots between the departures.
    """
    t0 = time.time()
    lost = weight if lost is None else lost
    S, A, T = cap.shape
    pos, col = {}, 0
    for f in flights:
        hi = min(T - 1, max(first[f], int(sched[f] // SLOT)) + window)
        ts = np.arange(first[f], hi + 1)
        pos[f] = (col, ts)
        col += len(ts)
    nx = col
    nq = S * A * T
    use_tail = beta > 0 and S > 1
    capped = budget is not None
    n = nx + nq + (1 + S if use_tail else 0) + capped
    c = np.zeros(n)
    const = 0.0
    R, C, V, lo, hi = [], [], [], [], []
    row = 0

    def add(cols, vals, l, u):
        nonlocal row
        R.append(np.full(len(cols), row))
        C.append(np.asarray(cols))
        V.append(np.asarray(vals, float))
        lo.append(l)
        hi.append(u)
        row += 1

    use = [[[] for _ in range(T)] for _ in range(A)]
    for f in flights:
        b, ts = pos[f]
        dl = np.maximum(0, ts * SLOT - sched[f])
        c[b:b + len(ts)] = weight[f] * delay_cost(dl, quad) - lost[f] * cancel_cost
        const += lost[f] * cancel_cost
        add(b + np.arange(len(ts)), np.ones(len(ts)), 0, 1)
        for k, t in enumerate(ts):
            if o[f] >= 0:
                use[o[f]][t].append(b + k)
            if d[f] >= 0 and t + dur_slots[f] < T:
                use[d[f]][t + dur_slots[f]].append(b + k)
    for f in flights:
        g = nxt[f]
        if g >= 0 and g in pos:
            bf, tf = pos[f]
            bg, tg = pos[g]
            for k, t in enumerate(tg):
                m = int(np.searchsorted(tf, t - L_next[f], side="right"))
                add(np.r_[bg + np.arange(k + 1), bf + np.arange(m)], np.r_[np.ones(k + 1), -np.ones(m)], -np.inf, 0)

    def qi(s, a, t):
        return nx + (s * A + a) * T + t

    for s in range(S):
        for a in range(A):
            for t in range(T):
                cols = use[a][t] + [qi(s, a, t)]
                vals = [1.] * len(use[a][t]) + [-1.]
                if t:
                    cols.append(qi(s, a, t - 1))
                    vals.append(1.)
                add(cols, vals, -np.inf, cap[s, a, t] - fixed[a, t] - (q0[a] if t == 0 else 0))
        c[nx + s * A * T: nx + (s + 1) * A * T] = (1 - (beta if use_tail else 0)) * prob[s] * queue_cost
    if use_tail:
        e = nx + nq
        c[e] = beta
        c[e + 1:] = beta * prob / (1 - alpha)
        for s in range(S):
            add(np.r_[np.arange(nx + s * A * T, nx + (s + 1) * A * T), e, e + 1 + s],
                np.r_[np.full(A * T, queue_cost), -1., -1.], -np.inf, 0)
    if capped:
        k = np.ones(len(weight)) if count is None else count
        c[n - 1] = 20 * cancel_cost
        add(np.r_[np.arange(nx), n - 1], np.r_[np.concatenate([np.full(len(pos[f][1]), -k[f]) for f in flights]), -1.],
            -np.inf, budget - sum(k[f] for f in flights))
    M = sparse.csr_array((np.concatenate(V), (np.concatenate(R), np.concatenate(C))), shape=(row, n))
    ub = np.full(n, np.inf)
    ub[:nx] = 1
    res = milp(c, integrality=np.r_[np.ones(nx), np.zeros(n - nx)], bounds=Bounds(0, ub),
               constraints=LinearConstraint(M, lo, hi), options={"time_limit": time_limit, "mip_rel_gap": gap})
    info = {"status": int(res.status), "termination": TERMINATION.get(int(res.status), "other"), "message": res.message,
            "tolerance": gap, "variables": n, "binaries": nx, "constraints": row,
            "seconds": time.time() - t0, "nonzeros": int(M.nnz)}
    if res.x is None:
        return Plan({}, [], info | {"incumbent": False, "gap": None, "solver_gap": None})
    slot, can = {}, []
    for f in flights:
        b, ts = pos[f]
        v = res.x[b:b + len(ts)]
        if len(v) and v.max() > .5:
            slot[f] = int(ts[v.argmax()])
        else:
            can.append(f)
    bound = finite(getattr(res, "mip_dual_bound", None))
    objective, bound = float(res.fun + const), None if bound is None else bound + const
    info |= {"incumbent": True, "objective": objective, "bound": bound, "gap": relative_gap(objective, bound),
             "solver_gap": finite(getattr(res, "mip_gap", None)),
             "queue_cost": float(queue_cost * (np.repeat(prob, A * T) * res.x[nx:nx + nq]).sum())}
    if capped:
        info["budget_violation"] = float(res.x[n - 1])
    return Plan(slot, can, info)
