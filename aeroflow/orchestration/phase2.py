"""Phase 2: hybrid recovery, cancellation limits, duration forecasts, risk, scope and scalability.

Stages: p2_duration, p2_val, p2_search, p2_scale, p2_final.
Everything is chosen on validation days. The search stops by itself. The policy list for the test period is
written to frozen.json before any test episode is simulated. The test set adds airports 16 to 50, which no
earlier recovery experiment used."""
from __future__ import annotations

import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np

from ..io import read_json, write_json
from . import replay as R

STAGES = ["p2_duration", "p2_val", "p2_search", "p2_scale", "p2_final"]
FORECASTS = ["none", "persistence", "climatology", "lgbm_local", "lgbm_graph", "gnn_no_edges", "gnn", "dur_history",
             "dur_quantile", "dur_survival"]
KEEP = ["cost_min", "excess_delay_min", "cancelled", "completed", "unfinished", "flights", "airborne_wait_min", "queue_wait_min",
        "p95_wait", "max_wait", "p95_delay", "peak_queue", "pax_delay_h", "pax_cancelled", "pax_late2h"]


def spec(dispatch, fc=None, **k):
    """A policy is a dispatch rule plus, when fc is set, a rolling MILP that consumes that forecast."""
    return {"dispatch": dispatch, "fc": fc} | k


ALIGNED = {"quad": 0., "tail": True}


def one(inst, name, s, preds, errors, nominal, c, seed, e, out, n_reps):
    from ..optimization.policies import MilpController, RatioForecast
    from ..simulation import engine as E
    from ..simulation.service import affected, measure
    rule = {"fcfs": E.fcfs, "af": E.arrivals_first, "af_hub": E.arrivals_first_hub, "greedy": E.greedy_downstream,
            "greedy_hub": E.greedy_hub, "head": E.head_start, "adaptive": E.adaptive}[s["dispatch"]]
    t0, reps, solves = time.time(), [], []
    step = s.get("replan", 2) * 60.
    roll = list(np.arange(inst.d_start, inst.d_start + c["horizon_h"] * 60, step))
    for k in range(n_reps):
        dr, ctl = E.draw(inst, seed + 7919 * k), None
        if s["fc"]:
            fc = RatioForecast(inst, nominal, preds[s["fc"]], errors if s.get("scenarios") else None)
            w = {"flight": np.ones(len(inst.sched)), "pax": inst.weight}
            if inst.cargo is not None:
                w["cargo"] = inst.cargo / max(1e-9, inst.cargo.mean())
                w["both"] = (w["pax"] + w["cargo"]) / 2
            scope = None
            if s.get("scope", 1) > 1:
                scope = neighbours(inst, s["scope"])
            lim = s.get("budget")
            ctl = MilpController(
                inst, fc, roll, time_limit=c["time_limit_s"] if lim is None else c["capped_limit_s"], beta=s.get("beta", 0.), scope=scope, tail=s.get("tail", False),
                weight=w[s.get("weight", "pax")], budget=None if lim is None else int(lim * affected(inst, c["horizon_h"]).sum()),
                queue_cost=s.get("queue", 1.5) * 15, quad=s.get("quad", 1 / 480.), cancel_cost=s.get("cancel", 240.), alpha=.8,
                gap=.01 if lim is None else .02)
        r = E.simulate(inst, dr, rule, ctl)
        bad = E.validate(inst, r)
        if bad:
            raise ValueError(f"{name} {e['id']}: {bad[:3]}")
        ref = E.reference(inst, dr, nominal)
        a = E.kpis(inst, r, ref)
        reps.append({k2: a[k2] for k2 in KEEP if k2 in a} | measure(inst, r, ref, c["horizon_h"]))
        solves += getattr(ctl, "solves", [])
    write_json(Path(out) / f"{e['id']}__{name}.json", {
        "episode": e, "policy": name, "spec": s, "reps": reps, "seconds": time.time() - t0,
        "solves": [{k: z.get(k) for k in ("seconds", "gap", "solver_gap", "termination", "incumbent", "binaries", "budget_violation")} for z in solves]})


def neighbours(inst, k):
    """The disrupted hub and the k - 1 airports sharing most flights with it."""
    h = inst.disrupted[0]
    n = np.zeros(len(inst.airports))
    for a, b in ((inst.origin, inst.dest), (inst.dest, inst.origin)):
        m = (a == h) & (b >= 0)
        n += np.bincount(b[m], minlength=len(n))
    n[h] = np.inf
    return np.argsort(-n, kind="stable")[:k].tolist()


class Bench:
    """Everything needed to score any policy on validation or test episodes, loaded once."""

    def __init__(self, run):
        self.run, self.c = run, run.cfg["replay"] | run.cfg["phase2"]
        self.p, self.nominal, self.cap, self.sp = R.context(run)
        self.preds = R.predictions(run, self.cap)
        for m in ("dur_history", "dur_quantile", "dur_survival"):
            self.preds[m] = R.fetch(run, m)
        self.errors = R.residuals(self.preds, self.cap, self.sp, self.c["hubs"], self.c["n_scenarios"], run.cfg["seed"])
        self.workers = int(os.environ.get("AEROFLOW_WORKERS", self.c["workers"]))

    def episodes(self, split):
        c, sev = self.c, self.c.get("severity", {})
        val = split != "test"
        e = R.episodes(self.p, self.nominal, self.cap, self.sp["allval" if val else "test"], c["hubs"] if val else c["test_hubs"],
                       c["val_episodes"] if val else 10 ** 6, self.run.cfg["seed"], **sev)
        return e[:c["test_cap"]] if not val and c.get("test_cap") else e

    def score(self, split, specs: dict) -> list[dict]:
        """split: val, search (validation days, one draw each) or test."""
        n_reps = self.c["reps"][split]
        out = self.run.work / f"p2_{split}"
        out.mkdir(exist_ok=True)
        eps, jobs = self.episodes(split), []
        with ProcessPoolExecutor(self.workers) as ex:
            for e in eps:
                todo = [n for n in specs if not (out / f"{e['id']}__{n}.json").exists()]
                if not todo:
                    continue
                inst, b0 = R.instance(R.flights_near(self.run, self.p.times[e["start_bin"]]), self.p, self.nominal, self.cap, e,
                                      self.c["horizon_h"])
                local = {m: v[b0:b0 + 60, e["j"]] for m, v in self.preds.items()}
                jobs += [ex.submit(one, inst, n, specs[n], local, self.errors, self.nominal, self.c, self.run.cfg["seed"], e, str(out), n_reps)
                         for n in todo]
            for j in as_completed(jobs):
                j.result()
        return [read_json(out / f"{e['id']}__{n}.json") for e in eps for n in specs]


def table(rows):
    """Episode means of every measure: {(policy, measure): array over episodes}."""
    eps = list(dict.fromkeys(r["episode"]["id"] for r in rows))
    names = list(dict.fromkeys(r["policy"] for r in rows))
    by = {(r["episode"]["id"], r["policy"]): r for r in rows}
    keys = list(rows[0]["reps"][0])
    return eps, names, by, {(p, k): np.array([np.mean([x[k] for x in by[e, p]["reps"]]) for e in eps]) for p in names for k in keys}


def boot(eps, n=3000):
    day = np.unique([e[-8:] for e in eps], return_inverse=True)[1]
    rng = np.random.default_rng(0)
    where = [np.nonzero(day == d)[0] for d in range(day.max() + 1)]
    return [np.concatenate([where[d] for d in rng.integers(0, len(where), len(where))]) for _ in range(n)], len(where)


def ci(z, draws):
    return [float(x) for x in np.quantile([z[i].mean() for i in draws], [.025, .975])]


def digest(rows, base="af") -> dict:
    """Means, paired intervals against the original schedule and arrivals first, win rates, tails and recovery."""
    eps, names, by, v = table(rows)
    draws, days = boot(eps)
    first = {n: by[eps[0], n]["spec"] for n in names}
    ep = [by[e, names[0]]["episode"] for e in eps]
    new = np.array([x["j"] >= 15 for x in ep])
    out = {}
    for p in names:
        c = v[p, "cost_min"]
        allc = np.sort([x["cost_min"] for e in eps for x in by[e, p]["reps"]])
        k = max(1, int(np.ceil(.1 * len(allc))))
        d = {"spec": first[p], "mean": {k2: float(v[p, k2].mean()) for (q, k2) in v if q == p and not k2.startswith("rec_")},
             "cost": {"median": float(np.median(c)), "p90": float(np.quantile(allc, .9)), "p95": float(np.quantile(allc, .95)),
                      "cvar90": float(allc[-k:].mean())}, "recovery": {}, "versus": {}}
        for q in ("fcfs", base):
            if q in names and q != p:
                z, b = c - v[q, "cost_min"], v[q, "cost_min"]
                d["versus"][q] = {"diff": float(z.mean()), "ci95": ci(z, draws), "pct": float(100 * z.mean() / b.mean()),
                                  "median_pct": float(np.median(100 * z / b)), "better": float((z < -1e-6).mean()),
                                  "worse": float((z > 1e-6).mean()), "worst_pct": float((100 * z / b).max()),
                                  "excess_ci95": ci(v[p, "excess_delay_min"] - v[q, "excess_delay_min"], draws),
                                  "new_airports_pct": float(100 * z[new].mean() / b[new].mean()) if new.any() else None,
                                  "tuned_airports_pct": float(100 * z[~new].mean() / b[~new].mean()) if (~new).any() else None}
        for r in ("hub_queue", "backlog", "network", "service", "delay"):
            m = np.array([[x[f"rec_{r}_min"], x[f"rec_{r}_status"]] for e in eps for x in by[e, p]["reps"]])
            d["recovery"][r] = {"median_min": float(np.median(m[:, 0])), "mean_min": float(m[:, 0].mean()),
                                "never_exceeded": float((m[:, 1] == 0).mean()), "not_recovered": float((m[:, 1] == 2).mean())}
        s = [z for e in eps for z in by[e, p]["solves"]]
        if s:
            d["solver"] = {"solves": len(s), "median_s": float(np.median([z["seconds"] for z in s])),
                           "max_s": float(max(z["seconds"] for z in s)), "max_solver_gap": max((z["solver_gap"] for z in s if z.get("solver_gap") is not None), default=None),
                           "no_incumbent": sum(not z["incumbent"] for z in s),
                           "budget_violations": sum((z["budget_violation"] or 0) > 1e-6 for z in s)}
        out[p] = d
    return {"episodes": len(eps), "days": days, "new_airport_episodes": int(new.sum()), "replications": len(rows[0]["reps"]), "policies": out}


def pairs(rows, wanted) -> dict:
    eps, names, _, v = table(rows)
    draws, _ = boot(eps)
    out = {}
    for a, b in wanted:
        if a in names and b in names:
            out[f"{a} minus {b}"] = {k: {"diff": float((z := v[a, k] - v[b, k]).mean()), "ci95": ci(z, draws)}
                                     for k in ("cost_min", "cancelled", "pax_delay_h", "excess_delay_min")}
    return out


def prices(rows) -> dict:
    """Re-score every policy under other assumed prices. The cost is linear, so no new simulation is needed."""
    _, names, _, v = table(rows)
    out = {}
    for a in (1., 1.3, 1.6, 2., 3.):
        for c in (120., 240., 480.):
            z = {p: float((v[p, "w_delay"] + (a - 1) * v[p, "w_air"] + c * v[p, "w_cancel"]).mean()) for p in names}
            out[f"air{a:g}_cancel{c:g}"] = dict(sorted(z.items(), key=lambda x: x[1])[:3]) | {k: z[k] for k in ("fcfs", "af") if k in z}
    return out


# stages
def p2_duration(run):
    from ..forecasting import capacity as K
    from ..forecasting import duration as D
    p, _, cap, sp = R.context(run)
    d = K.design(p, run.load("weather"), cap)
    r = D.fit(np.concatenate([d["local"], d["graph"]], -1), cap, sp, run.cfg["seed"])
    both = {k: np.concatenate([r["allval"][k], r["test"][k]]) for k in r["test"]}
    for kind in ("dur_history", "dur_quantile", "dur_survival"):
        a = D.paths(cap["ratio"].shape, both, kind)
        t, j = np.nonzero(np.isfinite(a).all(-1))
        run.save(kind, (a.shape, t.astype(np.int32), j.astype(np.int16), a[t, j]))
    n = run.cfg["replay"]["hubs"]
    run.report("p2_duration", {"train_rows": r["train_rows"], "train_censored": r["train_censored"],
                               "val": D.score(r["val"], n), "test": D.score(r["test"], len(p.codes))})


def first_round(cfg) -> dict:
    s = {k: spec(k) for k in ("fcfs", "af", "af_hub", "greedy", "greedy_hub", "head", "adaptive")}
    for d in ("fcfs", "af_hub", "af"):
        s[f"{d}+milp_old"] = spec(d, "climatology")
        s[f"{d}+milp"] = spec(d, "climatology", **ALIGNED)
    s["af+milp_linear"] = spec("af", "climatology", quad=0.)
    s["af+milp_tail"] = spec("af", "climatology", tail=True)
    for f in FORECASTS + ["oracle"]:
        if f != "climatology":
            s[f"af+milp_{f}"] = spec("af", f, **ALIGNED)
    for b in (0., .005, .01, .02, .05):
        s[f"af+milp_cap{b * 100:g}"] = spec("af", "climatology", budget=b, **ALIGNED)
    for b in (0., .5, 1.):
        s[f"af+milp_gnn_scen_b{b:g}"] = spec("af", "gnn", scenarios=True, beta=b, **ALIGNED)
    s["af+milp_scope"] = spec("af", "climatology", scope=cfg["scope"], **ALIGNED)
    return s


def p2_val(run):
    B = Bench(run)
    rows = B.score("val", first_round(B.c))
    run.report("p2_val", digest(rows) | {"prices": prices(rows), "paired": pairs(rows, [
        ("af+milp", "af+milp_old"), ("af+milp_linear", "af+milp_old"), ("af+milp_tail", "af+milp_old"), ("af+milp", "af"),
        ("af+milp_gnn", "af+milp"), ("af+milp_oracle", "af"), ("af+milp_scope", "af+milp")])})


def p2_search(run):
    """Improve two incumbents by one change at a time: lowest cost, and lowest cost with at most 1 percent cancelled.

    Each round scores every single change around the incumbent, keeps the best and stops when the gain is under
    0.5 percent or after the round limit. Every trial stays in the report."""
    B, V = Bench(run), read_json(run.dir / "p2_val.json")["result"]["policies"]
    cost = {m: V["af+milp" if m == "climatology" else f"af+milp_{m}"]["mean"]["cost_min"] for m in FORECASTS}
    order = sorted(cost, key=cost.get)
    rmse = {k: x["rmse"] for k, x in R.accuracy(run, {k: v for k, v in B.preds.items() if k in FORECASTS}, B.cap, B.sp["val"]).items()}
    disp = min(("af", "head", "adaptive"), key=lambda d: V[d]["mean"]["cost_min"])
    log, done = [], {}

    def run_specs(specs):
        rows = B.score("search", specs)
        _, names, _, v = table(rows)
        for n in names:
            done[n] = {"cost": float(v[n, "cost_min"].mean()), "cancelled": float(v[n, "cancelled"].mean())}

    def tag(s):
        return "_".join([s["dispatch"], s["fc"]] + [f"{k[:3]}{s[k]:g}" for k in sorted(s) if isinstance(s[k], (int, float)) and not isinstance(s[k], bool)])
    grid = {"queue": [1., 1.5, 2., 3.], "quad": [0., 1 / 480.], "cancel": [240., 360., 480.], "replan": [1, 2],
            "dispatch": ["af", "head", "adaptive"], "fc": order[:3]}
    best = {}
    for track, budget in (("cost", None), ("service", .01)):
        cur = spec(disp, order[0], queue=1.5, cancel=240., replan=2, **ALIGNED) | ({} if budget is None else {"budget": budget})
        run_specs({tag(cur): cur})
        for rnd in range(B.c["search_rounds"]):
            near = [cur | {k: x} for k, opts in grid.items() for x in opts if x != cur[k]]
            run_specs({tag(s): s for s in near})
            z = min(near, key=lambda s: done[tag(s)]["cost"])
            gain = 1 - done[tag(z)]["cost"] / done[tag(cur)]["cost"]
            log.append({"track": track, "round": rnd + 1, "from": tag(cur), "to": tag(z), "gain": gain,
                        "trials": {tag(s): done[tag(s)] for s in near}, "kept": gain > .005})
            if gain > 0:
                cur = z
            if gain <= .005:
                break
        best[track] = cur
    run.report("p2_search", {"decision_cost": cost, "rmse": rmse, "best_by_cost": order[0], "best_by_rmse": min(rmse, key=rmse.get),
                             "start_dispatch": disp, "rounds": log, "chosen": best})


def frozen(run) -> dict:
    """The complete list of policies for the test period, fixed by validation alone."""
    q = read_json(run.dir / "p2_search.json")["result"]
    A, S = q["chosen"]["cost"], q["chosen"]["service"]
    s = {k: spec(k) for k in ("fcfs", "af", "af_hub", "greedy", "greedy_hub", "head", "adaptive")}
    s["phase1_milp"] = spec("fcfs", "climatology")
    s["af+milp_old"] = spec("af", "climatology")
    s["hybrid"], s["hybrid_1pct"] = A, S
    s["hybrid_fcfs"], s["hybrid_af_hub"] = A | {"dispatch": "fcfs"}, A | {"dispatch": "af_hub"}
    for b in (0., .005, .01, .02, .05):
        s[f"hybrid_cap{b * 100:g}"] = A | {"budget": b}
    for f in FORECASTS + ["oracle"]:
        if f != A["fc"]:
            s[f"hybrid_fc_{f}"] = A | {"fc": f}
    for b in (0., .5, 1.):
        s[f"hybrid_scen_b{b:g}"] = A | {"fc": "gnn", "scenarios": True, "beta": b}
    for w in ("flight", "cargo", "both"):
        s[f"hybrid_w_{w}"] = A | {"weight": w}
    s["hybrid_scope"] = A | {"scope": run.cfg["phase2"]["scope"]}
    return s


def p2_final(run):
    B, s, f = Bench(run), frozen(run), run.dir / "frozen.json"
    if f.exists() and read_json(f)["policies"] != s:
        raise ValueError("the frozen policy list changed after test scoring began")
    if not f.exists():
        write_json(f, {"policies": s, "written": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
    rows = B.score("test", s)
    wanted = [("hybrid", "af"), ("hybrid", "phase1_milp"), ("hybrid", "af+milp_old"), ("hybrid_1pct", "af"), ("hybrid_cap0", "af"),
              ("hybrid", "hybrid_fcfs"), ("hybrid_af_hub", "af_hub"), ("hybrid_scen_b0", "hybrid_fc_gnn"), ("hybrid_scen_b1", "hybrid_scen_b0"),
              ("hybrid_scope", "hybrid"), ("hybrid_fc_oracle", "hybrid"), ("hybrid_fc_oracle", "af"), ("hybrid_w_flight", "hybrid")]
    wanted += [("hybrid", n) for n in s if n.startswith("hybrid_fc_") and n != "hybrid_fc_oracle"]
    acc = {m: x["rmse"] for m, x in R.accuracy(run, {k: v for k, v in B.preds.items() if k in FORECASTS}, B.cap, B.sp["test"]).items()}
    run.report("p2_final", digest(rows) | {"paired": pairs(rows, wanted), "prices": prices(rows), "rmse": acc})


def scale_one(inst, forecast, now, k, T, method, limit, e):
    import resource

    from ..optimization import decompose, recovery
    from ..optimization.policies import MilpController
    from ..simulation.engine import arrivals_first, draw, simulate
    got = {}

    class Probe(MilpController):
        def __call__(self, t, st):
            got["p"] = self.problem(t, st)
            return {}
    simulate(inst, draw(inst, 0), arrivals_first, Probe(inst, forecast, [now], T=T, scope=neighbours(inst, k), tail=True))
    p, kw = got["p"], {"quad": 0., "queue_cost": 1.5 * 15}
    if method == "full":
        r = recovery.solve(**p, time_limit=limit, **kw)
        z = {"seconds": r.info["seconds"], "found": r.info["incumbent"], "gap": r.info["gap"], "solver_gap": r.info["solver_gap"], "variables": r.info["variables"],
             "binaries": r.info["binaries"], "constraints": r.info["constraints"], "cancel": len(r.cancel),
             "objective": decompose.evaluate(r.slot, p, **kw) if r.info["incumbent"] else None}
    else:
        slot, info = decompose.solve(p, time_limit=limit / 6, **kw)
        z = info | {"found": True, "cancel": len(p["flights"]) - len(slot)}
    return {"episode": e["id"], "airports": k, "slots": T, "method": method, "flights": len(p["flights"]),
            "peak_gb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2 ** 20} | z


def p2_scale(run):
    """The same planning problem solved whole and split by airport community, for growing networks."""
    from ..optimization.policies import RatioForecast
    B = Bench(run)
    c, out = B.c, run.work / "p2_scale"
    out.mkdir(exist_ok=True)
    eps = B.episodes("val")
    eps = [eps[i] for i in np.linspace(0, len(eps) - 1, c["scale_episodes"]).round().astype(int)]
    jobs = {}
    with ProcessPoolExecutor(max(1, min(B.workers, c["scale_workers"])), max_tasks_per_child=1) as ex:
        for e in {x["id"]: x for x in eps}.values():
            inst, b0 = R.instance(R.flights_near(run, B.p.times[e["start_bin"]]), B.p, B.nominal, B.cap, e, c["horizon_h"])
            f = RatioForecast(inst, B.nominal, B.preds["climatology"][b0:b0 + 60, e["j"]])
            for k in c["scale_airports"]:
                for T in c["scale_slots"]:
                    for m in ("full", "split"):
                        name = out / f"{e['id']}_{k}_{T}_{m}.json"
                        if not name.exists():
                            jobs[ex.submit(scale_one, inst, f, inst.d_start, k, T, m, c["scale_limit_s"], e)] = name
        for j in as_completed(jobs):
            write_json(jobs[j], j.result())
    rows = [read_json(f) for f in sorted(out.glob("*.json"))]
    table_ = []
    for k in c["scale_airports"]:
        for T in c["scale_slots"]:
            a = {r["episode"]: r for r in rows if (r["airports"], r["slots"], r["method"]) == (k, T, "full")}
            b = {r["episode"]: r for r in rows if (r["airports"], r["slots"], r["method"]) == (k, T, "split")}
            both = [i for i in a if i in b and a[i]["found"]]
            f = list(a.values())
            table_.append({"airports": k, "slots": T, "flights": float(np.mean([r["flights"] for r in f])),
                           "binaries": float(np.mean([r["binaries"] for r in f])), "constraints": float(np.mean([r["constraints"] for r in f])),
                           "full_s": float(np.mean([r["seconds"] for r in f])), "full_found": float(np.mean([r["found"] for r in f])),
                           "full_solver_gap_max": max((r["solver_gap"] for r in f if r.get("solver_gap") is not None), default=None), "full_gb": float(max(r["peak_gb"] for r in f)),
                           "split_s": float(np.mean([r["seconds"] for r in b.values()])), "split_gb": float(max(r["peak_gb"] for r in b.values())),
                           "split_cost_pct": float(np.mean([100 * (b[i]["objective"] / a[i]["objective"] - 1) for i in both])) if both else None})
    run.report("p2_scale", {"episodes": len({r["episode"] for r in rows}), "time_limit_s": c["scale_limit_s"], "table": table_})
