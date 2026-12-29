"""Round two: replay real capacity losses, plan with learned forecasts, weight flights by passengers.

Stages: loads, cap_tabular, cap_gnn, replay_val, replay_select, replay_final.
Candidates and settings are chosen on validation. The test period is scored once afterwards.
"""
from __future__ import annotations

import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import polars as pl

from ..io import read_json, write_json

STAGES = ["loads", "cap_tabular", "cap_gnn", "replay_val", "replay_select", "replay_final"]
MODELS = ["none", "persistence", "climatology", "lgbm_local", "lgbm_graph", "gnn_no_edges", "gnn", "gnn_scenarios", "oracle"]
RULES = ["original_fcfs", "arrivals_first", "opt_fcfs_climatology", "opt_unweighted_gnn"]
POLICIES = RULES + [f"opt_{m}" for m in MODELS]
KEYS = ["cost_min", "delay_min", "excess_delay_min", "cancelled", "airborne_wait_min", "queue_wait_min", "p95_wait",
        "peak_queue", "recovery_min", "p95_delay", "unfinished", "pax_delay_h", "pax_cancelled", "pax_late2h",
        "cargo_exposed_lb"]


def context(run):
    from ..forecasting import capacity as K
    from ..simulation.episodes import nominal_capacity
    p, s = run.load("panel"), run.cfg["splits"]
    tr = p.times < np.datetime64(s["train_end"])
    nominal = nominal_capacity(p.moves, tr)
    return p, nominal, K.implied(p, nominal, tr, run.cfg["replay"].get("min_queue", 8)), K.splits(p.times, s["train_end"], s["val_end"])


def keep(run, name, a, cap):
    """Store forecasts for congested airports only, about a tenth of all rows."""
    t, j = np.nonzero(cap["active"] & np.isfinite(a).all(-1))
    run.save(name, (a.shape, t.astype(np.int32), j.astype(np.int16), a[t, j].astype(np.float32)))


def fetch(run, name) -> np.ndarray:
    shape, t, j, v = run.load(name)
    out = np.full(shape, np.nan, np.float32)
    out[t, j] = v
    return out


def loads(run):
    from ..data import t100
    cfg = run.cfg["data"]
    df = run.flights()
    if run.synthetic:
        df.with_columns(est_pax=pl.lit(100.), est_cargo_lb=pl.lit(50.)).select("est_pax", "est_cargo_lb").write_parquet(run.work / "loads.parquet")
        run.report("loads", {"source_share": {"synthetic constant": 1.}})
        return
    t = t100.monthly(range(cfg["start"][0], cfg["end"][0] + 1))
    a = t100.attach(df.select("carrier", "origin", "dest", "sched_dep"), t)
    a.select("est_pax", "est_cargo_lb").write_parquet(run.work / "loads.parquet")
    src = a["load_source"].value_counts(normalize=True)
    run.report("loads", {"source_share": dict(zip(src["load_source"], src["proportion"])), "mean_pax": a["est_pax"].mean(),
                         "mean_cargo_lb": a["est_cargo_lb"].mean(), "median_cargo_lb": a["est_cargo_lb"].median(),
                         "route_months": t.height})


def cap_tabular(run):
    from ..forecasting import capacity as K
    p, _, cap, sp = context(run)
    d = K.design(p, run.load("weather"), cap)
    keep(run, "cap_climatology", K.climatology_predict(K.climatology(cap, sp), cap), cap)
    for name, g in (("lgbm_local", False), ("lgbm_graph", True)):
        if not (run.work / f"cap_{name}.pkl").exists():
            t = time.time()
            keep(run, f"cap_{name}", K.fit_lgbm(d, cap, sp, g, run.cfg["seed"]), cap)
            run.registry("capacity", name, time.time() - t, {})


def cap_gnn(run):
    """Five seeds each, averaged. The same model without edges isolates the value of the network."""
    from ..forecasting import capacity as K
    p, _, cap, sp = context(run)
    d = K.design(p, run.load("weather"), cap)
    c = run.cfg["replay"]
    for name, g in (("gnn", True), ("gnn_no_edges", False)):
        parts = []
        for k in range(c["gnn_seeds"]):
            f = f"cap_{name}_seed{k}"
            if not (run.work / f"{f}.pkl").exists():
                out, info = K.fit_gnn(d, p, cap, sp, g, run.cfg["seed"] + k, epochs=c["gnn_epochs"])
                keep(run, f, out, cap)
                run.registry("capacity", f"{name}_seed{k}", info["seconds"], {"mse": info["stop_loss"]}, info["device"])
            parts.append(fetch(run, f))
        keep(run, f"cap_{name}", np.mean(parts, 0), cap)


def predictions(run, cap) -> dict:
    from ..forecasting.capacity import LEADS, future
    T, N = cap["ratio"].shape
    t, j = np.nonzero(np.ones((T - LEADS, N), bool))
    oracle = np.ones((T, N, LEADS), np.float32)
    oracle[t, j] = future(cap["ratio"], t, j)
    return {"none": np.ones((T, N, LEADS), np.float32), "persistence": np.repeat(cap["known"][..., None], LEADS, 2),
            **{m: fetch(run, f"cap_{m}") for m in ("climatology", "lgbm_local", "lgbm_graph", "gnn_no_edges", "gnn")},
            "oracle": oracle}


def episodes(p, nominal, cap, mask, hubs: int, most: int, seed: int, depth=.6, busy=.6, min_bins=4) -> list[dict]:
    """Hub days with at least min_bins half hours of deep, queue-backed capacity loss during busy periods."""
    dem = p.sched_dep + p.sched_arr
    dem = dem + np.concatenate([dem[1:], dem[-1:]])
    out = []
    for j in range(min(hubs, len(p.codes))):
        s = cap["binding"][:, j] & (cap["ratio"][:, j] <= depth) & (dem[:, j] >= busy * nominal[j]) & mask
        day = (p.times - np.timedelta64(9 * 60, "m")).astype("datetime64[D]")      # days break at 09:00 UTC
        for d in np.unique(day[s]):
            b = np.nonzero(s & (day == d))[0]
            if len(b) >= min_bins and b[0] >= 8:
                out.append({"airport": p.codes[j], "j": j, "start_bin": int(b[0]), "low_bins": len(b),
                            "id": f"{p.codes[j]}{str(d).replace('-', '')}", "worst": float(cap["ratio"][b, j].min())})
    if not out:
        raise ValueError("no capacity-loss episodes match the thresholds")
    r = np.random.default_rng(seed)
    if len(out) > most:
        out = [out[i] for i in np.sort(r.choice(len(out), most, replace=False))]
    return out


def instance(df, p, nominal, cap, e, horizon_h):
    from ..simulation.episodes import PRE_H, build
    b0 = e["start_bin"] - PRE_H * 2
    ratio = np.ones(int((PRE_H + horizon_h + 24) * 2))
    n = min(len(ratio), len(p.times) - b0, (PRE_H + horizon_h + 6) * 2)
    ratio[:n] = cap["ratio"][b0:b0 + n, e["j"]]
    return build(df, p.codes, nominal, [e["airport"]], p.times[e["start_bin"]], 0, 1., horizon_h,
                 include_cancelled=True, ratio=ratio), b0


def flights_near(run, t, days=2):
    f = pl.concat([pl.scan_parquet(run.work / "flights.parquet"), pl.scan_parquet(run.work / "loads.parquet")],
                  how="horizontal")
    a = t.astype("datetime64[us]").item()
    import datetime as dt
    return f.filter(pl.col("sched_dep").is_between(a - dt.timedelta(days=1), a + dt.timedelta(days=days))).collect()


def one(inst, pol, preds, errors, nominal, c, seed, e, out, prices):
    """One policy on one real episode over shared random draws."""
    from ..optimization.policies import MilpController, RatioForecast
    from ..simulation.engine import arrivals_first, draw, fcfs, kpis, reference, simulate, validate
    t0, reps, solves = time.time(), [], []
    disc = fcfs if pol in ("original_fcfs", "opt_fcfs_climatology") else arrivals_first
    roll = list(np.arange(inst.d_start, inst.d_start + c["horizon_h"] * 60, c["replan_h"] * 60.))
    for k in range(c["mc_reps"]):
        dr, ctl = draw(inst, seed + 7919 * k), None
        if pol.startswith("opt_"):
            m = {"opt_fcfs_climatology": "climatology", "opt_unweighted_gnn": "gnn"}.get(pol, pol[4:])
            fc = RatioForecast(inst, nominal, preds["gnn" if m == "gnn_scenarios" else m],
                               errors if m == "gnn_scenarios" else None)
            q = prices["fcfs"] if disc is fcfs else prices["arrivals_first"]
            ctl = MilpController(inst, fc, roll, time_limit=c["time_limit_s"], queue_cost=q * 15,
                                 weight=np.ones(len(inst.sched)) if pol == "opt_unweighted_gnn" else None)
        r = simulate(inst, dr, disc, ctl)
        bad = validate(inst, r)
        if bad:
            raise ValueError(f"{pol} {e['id']}: {bad[:3]}")
        reps.append(kpis(inst, r, reference(inst, dr, nominal)))
        solves += getattr(ctl, "solves", [])
    write_json(Path(out) / f"{e['id']}__{pol}.json", {"episode": e, "policy": pol, "reps": reps, "solves": [
        {k: s.get(k) for k in ("seconds", "gap", "solver_gap", "termination", "incumbent", "binaries")} for s in solves], "seconds": time.time() - t0})


def residuals(preds, cap, sp, hubs, n, seed):
    """Joint error paths of the graph network from the second half of validation."""
    from ..forecasting.capacity import future, rows
    act = cap["active"].copy()
    act[:, hubs:] = False
    t, j = rows(sp["val"], act)
    e = future(cap["ratio"], t, j) - preds["gnn"][t, j]
    s = np.random.default_rng(seed).choice(len(e), n, replace=False)
    return e[s]


def replay(run, split, policies=None, prices=None, tag=None):
    c = run.cfg["replay"]
    p, nominal, cap, sp = context(run)
    preds = predictions(run, cap)
    errors = residuals(preds, cap, sp, c["hubs"], c["n_scenarios"], run.cfg["seed"])
    eps = episodes(p, nominal, cap, sp["allval" if split == "val" else "test"], c["hubs"],
                   c["episodes_val"] if split == "val" else c["episodes_test"], run.cfg["seed"], **c.get("severity", {}))
    out = run.work / f"replay_{tag or split}"
    out.mkdir(exist_ok=True)
    write_json(run.dir / "prices.json", prices) if prices and split == "val" and not tag else None
    prices = prices or read_json(run.dir / "prices.json")
    jobs, workers = [], int(os.environ.get("AEROFLOW_WORKERS", c["workers"]))
    with ProcessPoolExecutor(workers) as ex:
        for e in eps:
            todo = [x for x in (policies or POLICIES) if not (out / f"{e['id']}__{x}.json").exists()]
            if not todo:
                continue
            inst, b0 = instance(flights_near(run, p.times[e["start_bin"]]), p, nominal, cap, e, c["horizon_h"])
            local = {m: v[b0:b0 + 60, e["j"]] for m, v in preds.items()}
            jobs += [ex.submit(one, inst, x, local, errors, nominal, c, run.cfg["seed"], e, str(out), prices) for x in todo]
        for j in as_completed(jobs):
            j.result()
    return [read_json(f) for f in sorted(out.glob("*.json"))], preds, cap, sp


def summary(rows) -> dict:
    eps = sorted({r["episode"]["id"] for r in rows})
    names = list(dict.fromkeys(r["policy"] for r in rows))
    by = {(r["episode"]["id"], r["policy"]): r for r in rows}
    v = {(p, k): np.array([np.mean([x[k] for x in by[e, p]["reps"]]) for e in eps]) for p in names for k in KEYS}
    # Resample calendar days, because two hubs can share one storm.
    day = np.unique([e[-8:] for e in eps], return_inverse=True)[1]
    rng = np.random.default_rng(0)
    draws = [np.concatenate([np.nonzero(day == d)[0] for d in rng.integers(0, day.max() + 1, day.max() + 1)])
             for _ in range(3000)]

    def diff(a, b, k):
        z = v[a, k] - v[b, k]
        return {"diff": float(z.mean()), "ci95": np.quantile([z[i].mean() for i in draws], [.025, .975]).tolist()}
    out = {}
    for p in names:
        out[p] = {k: {"mean": float(v[p, k].mean()), "vs_original": (x := diff(p, "original_fcfs", k))["diff"],
                      "ci95": x["ci95"]} for k in KEYS if "original_fcfs" in names}
        s = [z for e in eps for z in by[e, p]["solves"]]
        if s:
            out[p]["solver"] = {"solves": len(s), "median_s": float(np.median([z["seconds"] for z in s])),
                                "max_s": max(z["seconds"] for z in s), "no_incumbent": sum(not z["incumbent"] for z in s)}
    pairs = [("opt_climatology", "arrivals_first"), ("opt_gnn", "arrivals_first"), ("opt_gnn", "opt_climatology"),
             ("opt_gnn", "opt_none"), ("opt_gnn", "opt_persistence"), ("opt_gnn", "opt_gnn_no_edges"),
             ("opt_lgbm_graph", "opt_lgbm_local"), ("opt_gnn_scenarios", "opt_gnn"), ("opt_oracle", "opt_gnn"),
             ("opt_climatology", "opt_fcfs_climatology"), ("opt_gnn", "opt_unweighted_gnn")]
    return {"episodes": len(eps), "days": int(day.max() + 1), "replications": len(rows[0]["reps"]), "policies": out,
            "paired": {f"{a} minus {b}": {k: diff(a, b, k) for k in ("cost_min", "pax_delay_h", "pax_cancelled")}
                       for a, b in pairs if a in names and b in names},
            "wins_vs_arrivals_first": {p: float((v[p, "cost_min"] < v["arrivals_first", "cost_min"]).mean())
                                       for p in names} if "arrivals_first" in names else {},
            "list": [by[e, names[0]]["episode"] for e in eps]}


def replay_val(run):
    """First pick the queue price for each discipline, then score every candidate, all on validation."""
    c, best = run.cfg["replay"], {}
    trial = {}
    for disc, pol in (("fcfs", "opt_fcfs_climatology"), ("arrivals_first", "opt_climatology")):
        for q in c["queue_prices"]:
            rows, *_ = replay(run, "val", [pol], {"fcfs": q, "arrivals_first": q}, f"price_{disc}_{q}")
            trial[f"{disc}_{q}"] = float(np.mean([x["cost_min"] for r in rows for x in r["reps"]]))
        best[disc] = min(c["queue_prices"], key=lambda q: trial[f"{disc}_{q}"])
    rows, *_ = replay(run, "val", None, best)
    run.report("replay_val", summary(rows) | {"price_trials": trial, "prices": best})


def accuracy(run, preds, cap, mask):
    from ..forecasting.capacity import score
    return {m: score(v, cap, mask, range(run.cfg["replay"]["hubs"])) for m, v in preds.items() if m != "oracle"}


def replay_select(run):
    """Two ways to choose a forecaster on validation: lowest forecast error, or lowest cost of its decisions."""
    _, _, cap, sp = context(run)
    acc = accuracy(run, predictions(run, cap), cap, sp["val"])
    cost = {m: read_json(run.dir / "replay_val.json")["result"]["policies"][f"opt_{m}"]["cost_min"]["mean"]
            for m in MODELS if m not in ("oracle", "gnn_scenarios")}
    run.report("replay_selection", {"accuracy_val": acc, "decision_cost_val": cost,
                                    "by_accuracy": min(cost, key=lambda m: acc[m]["rmse"]),
                                    "by_decision": min(cost, key=cost.get)})


def replay_final(run):
    rows, preds, cap, sp = replay(run, "test")
    run.report("replay_final", summary(rows) | {"accuracy": accuracy(run, preds, cap, sp["test"])})
