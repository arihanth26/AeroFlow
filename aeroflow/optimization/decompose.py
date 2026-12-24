"""Split a multi-airport recovery plan into aircraft groups that follow the airport communities.

Each aircraft's whole chain of flights belongs to one group, so no aircraft constraint crosses groups. Groups
share runways. They are solved in turn while the other groups' current movements occupy the runway, which means
the combined plan is always feasible and its cost can be compared directly with the undivided model."""
from __future__ import annotations

import time

import numpy as np

from . import recovery
from .recovery import SLOT, delay_cost


def evaluate(slot: dict, p: dict, cancel_cost=240., queue_cost=1.5 * SLOT, quad=1 / 480.) -> float:
    """Objective of any plan for a single capacity profile."""
    cap, use = p["cap"][0], p["fixed"].copy()
    _A, T = cap.shape
    lost = p.get("lost", p["weight"])
    z = 0.
    for f in p["flights"]:
        if f not in slot:
            z += lost[f] * cancel_cost
            continue
        t = slot[f]
        z += p["weight"][f] * delay_cost(max(0., t * SLOT - p["sched"][f]), quad)
        occupy(use, p, f, t, T)
    q = np.asarray(p["q0"], float).copy()
    for t in range(T):
        q = np.maximum(0, q + use[:, t] - cap[:, t])
        z += queue_cost * q.sum()
    return float(z)


def occupy(use, p, f, t, T):
    if p["o"][f] >= 0:
        use[p["o"][f], t] += 1
    k = t + p["dur_slots"][f]
    if p["d"][f] >= 0 and k < T:
        use[p["d"][f], k] += 1


def communities(p: dict, A: int, most: int) -> np.ndarray:
    """Group of each modelled airport, from modularity on the flights between them."""
    import networkx as nx
    g = nx.Graph()
    g.add_nodes_from(range(A))
    for f in p["flights"]:
        a, b = int(p["o"][f]), int(p["d"][f])
        if a >= 0 and b >= 0 and a != b:
            g.add_edge(a, b, weight=g.get_edge_data(a, b, {"weight": 0})["weight"] + 1)
    if A <= 1 or not g.number_of_edges():
        return np.zeros(A, int)
    k = min(most, A)
    parts = nx.community.greedy_modularity_communities(g, weight="weight", cutoff=k, best_n=k)
    out = np.zeros(A, int)
    for i, c in enumerate(parts):
        out[list(c)] = i
    return out


def solve(p: dict, most=6, passes=2, time_limit=60., **costs) -> tuple[dict, dict]:
    t0, (_, A, T) = time.time(), p["cap"].shape
    com = communities(p, A, most)
    inside, chain, votes = set(p["flights"]), {}, {}
    for f in p["flights"]:                      # in schedule order, so a parent comes before its next leg
        chain.setdefault(f, f)
        g = p["nxt"][f]
        if g in inside:
            chain[g] = chain[f]
        v = votes.setdefault(chain[f], np.zeros(com.max() + 1))
        for a in (p["o"][f], p["d"][f]):
            if a >= 0:
                v[com[a]] += 1
    group = {f: int(votes[chain[f]].argmax()) for f in p["flights"]}
    slot = {f: p["first"][f] for f in p["flights"]}
    best, steps = evaluate(slot, p, **costs), 0
    for _ in range(passes):
        before = best
        for b in np.unique(list(group.values())):
            mine = [f for f in p["flights"] if group[f] == b]
            use = p["fixed"].copy()
            for f, t in slot.items():
                if group[f] != b:
                    occupy(use, p, f, t, T)
            r = recovery.solve(**(p | {"flights": mine, "fixed": use}), time_limit=time_limit, **costs)
            steps += 1
            if not r.info["incumbent"]:
                continue
            new = {f: t for f, t in slot.items() if group[f] != b} | r.slot
            z = evaluate(new, p, **costs)
            if z < best - 1e-6:
                slot, best = new, z
        if before - best < 1e-3 * before:
            break
    return slot, {"objective": best, "seconds": time.time() - t0, "groups": int(com.max() + 1), "subproblems": steps}
