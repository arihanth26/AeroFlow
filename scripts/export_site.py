"""Build web/public/data from validated run outputs. The website, report and README read only these files.

Usage: python scripts/export_site.py --run-id full [--skip-scenarios]
Sections whose run has not finished are written as null, and every reader shows them as pending.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import sys
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aeroflow.data import airports as AP
from aeroflow.evaluation import economic_impact, phase2_benchmark
from aeroflow.io import read_json, write_json
from aeroflow.optimization.policies import CapacityForecast, MilpController, make
from aeroflow.optimization.recovery import relative_gap
from aeroflow.orchestration.pipeline import Run
from aeroflow.simulation import episodes as E
from aeroflow.simulation.engine import draw, kpis, queue_on, reference, simulate, validate

OUT = Path("web/public/data")
SCENARIOS = [  # assumed stress scenarios on real published schedules, validation period
    ("atl", "Atlanta loses 60% of runway capacity", "ATL", "2024-06-14T17:00", 240, .4),
    ("ord", "Chicago O'Hare loses 60% of runway capacity", "ORD", "2024-06-14T16:00", 240, .4),
    ("dfw", "Dallas Fort Worth loses 40% for six hours", "DFW", "2024-06-14T15:00", 360, .6),
    ("den", "Denver shuts its runways for 90 minutes", "DEN", "2024-06-14T18:00", 90, 0.),
]
POLICIES = ["original_fcfs", "ration_by_schedule", "milp_historical"]
CASES = [("notam", "2023-01-11", None), ("gerri", "2024-01-12", "ORD"), ("crowdstrike", "2024-07-19", "ATL")]


def r1(x):
    return [None if not np.isfinite(v) else round(float(v), 1) for v in x]


def eda(lf: pl.LazyFrame) -> dict:
    df = lf.select("sched_dep", "carrier", "dep_delay", "arr_delay", "cancelled").with_columns(
        pl.col("carrier").cast(pl.Categorical)).collect()
    fl = df.filter(~pl.col("cancelled")).select("dep_delay", "arr_delay")
    d = fl["dep_delay"].drop_nulls().to_numpy()
    q = [.5, .75, .9, .95, .99, .999]
    edges = np.array([-60, -15, -10, -5, 0, 5, 10, 15, 30, 45, 60, 90, 120, 180, 240, 360, 1e6])
    h = np.histogram(d, edges)[0]
    m = df.group_by(pl.col("sched_dep").dt.strftime("%Y-%m").alias("month")).agg(
        flights=pl.len(), cancelled=pl.col("cancelled").mean(),
        late15=(pl.col("arr_delay") >= 15).mean(), delay=pl.col("dep_delay").clip(0).mean()).sort("month")
    m = m.filter(pl.col("flights") > 10000)
    c = df.group_by("carrier").agg(flights=pl.len(), cancelled=pl.col("cancelled").mean(),
                                   late15=(pl.col("arr_delay") >= 15).mean()).sort("flights", descending=True)
    absorbed = fl.select((pl.col("dep_delay") - pl.col("arr_delay")).mean()).item()
    out = {"quantiles": dict(zip(map(str, q), np.quantile(d, q).tolist())), "mean": float(d.mean()),
           "hist": {"edges": edges.tolist(), "counts": h.tolist()}, "monthly": m.to_dicts(),
           "carriers": c.to_dicts(), "en_route_recovery_min": float(absorbed),
           "cancel_rate": float(df["cancelled"].mean()),
           "late15_rate": float(df.select((pl.col("arr_delay") >= 15).mean()).item())}
    del df, fl
    t = lf.filter(~pl.col("cancelled") & pl.col("tail").is_not_null()).select(
        pl.col("tail").hash().alias("tail"), pl.col("origin").hash().alias("origin"),
        pl.col("dest").hash().alias("dest"), "sched_dep", "sched_arr", "dep_delay", "arr_delay").collect()
    t = t.sort(["tail", "sched_dep"]).with_columns(
        pt=pl.col("tail").shift(1), pd=pl.col("dest").shift(1), pa=pl.col("arr_delay").shift(1),
        ps=pl.col("sched_arr").shift(1))
    t = t.filter((pl.col("pt") == pl.col("tail")) & (pl.col("pd") == pl.col("origin"))
                 & ((pl.col("sched_dep") - pl.col("ps")).dt.total_minutes().is_between(20, 180)))
    prop = []
    for lo, hi in ((-60, 0), (0, 15), (15, 30), (30, 60), (60, 120), (120, 240)):
        s = t.filter(pl.col("pa").is_between(lo, hi, closed="left"))["dep_delay"].drop_nulls().to_numpy()
        prop.append({"lo": lo, "hi": hi, "n": len(s), "mean": float(s.mean()),
                     "q25": float(np.quantile(s, .25)), "q75": float(np.quantile(s, .75))})
    return out | {"propagation": prop}


def airports(lf, p, net, nominal) -> dict:
    a = {}
    com = {v: i for i, c in enumerate(net["communities"]) for v in c}
    st = lf.group_by("origin").agg(delay=pl.col("dep_delay").clip(0).mean(), cancelled=pl.col("cancelled").mean(),
                                   flights=pl.len()).collect()
    st = {r["origin"]: r for r in st.to_dicts()}
    for i, c in enumerate(p.codes):
        x = AP.info(c)
        a[c] = {"code": c, "name": x["name"] if c != "PBI" else "Palm Beach International", "lat": x["lat"],
                "lon": x["lon"], "community": com[c], "departures": st[c]["flights"], "mean_delay": st[c]["delay"],
                "cancel_rate": st[c]["cancelled"], "capacity": float(nominal[i]),
                "centrality": {k: v[c] for k, v in net["centrality"].items()}, "removal": net["removal"][c]}
    return a


def calendar(p) -> dict:
    """Mean departure delay by local weekday and hour, over the whole study window."""
    from aeroflow.features.panel import known_future
    f, n = known_future(p, 0)
    hr, dw = f[..., n.index("local_hour")].astype(int), f[..., n.index("day_of_week")].astype(int)
    out = {}
    for j, c in enumerate(p.codes):
        k = dw[:, j] * 24 + hr[:, j]
        s, m = np.bincount(k, p.delay_sum[:, j], 168), np.bincount(k, p.delay_n[:, j], 168)
        out[c] = [round(float(x), 1) if y >= 50 else None for x, y in zip(s / np.maximum(m, 1), m)]
    return out


def routes(p, top=260) -> list:
    od = p.od + p.od.T
    i, j = np.triu_indices(len(p.codes), 1)
    o = np.argsort(-od[i, j])[:top]
    return [[p.codes[i[k]], p.codes[j[k]], int(od[i[k], j[k]])] for k in o]


def scenario(lf, p, nominal, dur, rc, seed, s) -> dict:
    sid, title, hub, start, minutes, factor = s
    day = dt.datetime.fromisoformat(start)
    df = lf.filter(pl.col("sched_dep").is_between(day - dt.timedelta(days=1), day + dt.timedelta(days=2))).collect()
    inst = E.build(df, p.codes, nominal, [hub], np.datetime64(start, "m"), minutes, factor, rc["horizon_h"])
    h = inst.airports.index(hub)
    dr = draw(inst, seed)
    ref = reference(inst, dr, nominal)
    # Show flights that touch the hub, plus every later leg of the same aircraft.
    keep = set(np.nonzero((inst.origin == h) | (inst.dest == h))[0].tolist())
    for i in list(keep):
        g = inst.next[i]
        while g >= 0:
            keep.add(int(g))
            g = inst.next[g]
    keep = sorted(keep)
    pos = {i: k for k, i in enumerate(keep)}
    t0 = np.datetime64(start, "m") - np.timedelta64(E.PRE_H * 60, "m")
    od = [x.rsplit(" ", 1) for x in inst.ids]
    out = {"id": sid, "title": title, "hub": hub, "start_utc": str(t0), "disruption": [inst.d_start,
           inst.d_start + minutes], "factor": factor, "nominal": float(nominal[h]), "seed": seed,
           "capacity": inst.capacity[h][:96].tolist(), "network_flights": len(inst.sched),
           "flights": [{"id": od[i][0], "o": od[i][1].split("-")[0], "d": od[i][1].split("-")[1],
                        "s": round(float(inst.sched[i]), 1), "b": round(float(inst.dur[i]), 1),
                        "p": pos.get(int(inst.prev[i]), -1)} for i in keep], "policies": {}}
    codes = {f[k] for f in out["flights"] for k in ("o", "d")}
    out["places"] = {c: [round(AP.info(c)["lat"], 3), round(AP.info(c)["lon"], 3)] for c in sorted(codes)}
    for name in ["no_disruption", *POLICIES]:
        disc, ctl = None, None
        if name == "no_disruption":
            r = ref
        else:
            disc, ctl = make(name, inst, nominal, dur, rc, seed)
            r = simulate(inst, dr, disc, ctl)
        bad = validate(inst, r)
        if bad:
            raise ValueError(f"{sid} {name}: {bad}")
        queue = queue_on(r, h, np.arange(0, 60 * 24, 5.))
        # Airports without a modeled runway have no queue: the request time is the movement time.
        asked = np.where(np.isnan(r["asked"]), np.stack([r["dep"], r["arr"]], 1), r["asked"])
        out["policies"][name] = {
            "asked_dep": r1(asked[keep, 0]), "dep": r1(r["dep"][keep]), "asked_arr": r1(asked[keep, 1]),
            "arr": r1(r["arr"][keep]), "cancelled": [k for k, i in enumerate(keep) if r["status"][i] == "cancelled"],
            "queue5": queue.tolist(), "kpis": kpis(inst, r, ref),
            "solves": [{k: v for k, v in z.items() if k not in ("message", "status", "tolerance")}
                       for z in getattr(ctl, "solves", [])]}
        print(sid, name, {k: round(v) for k, v in out["policies"][name]["kpis"].items()}, flush=True)
    return out


def correct_gaps():
    """Recompute displayed gaps in stored files from the stored plan cost and bound. Nothing is solved again.

    Files written before this correction hold only the solver's own gap, under the name "gap"."""
    for f in sorted((OUT / "scenarios").glob("*.json")):
        x = read_json(f)
        for r in x["policies"].values():
            for z in r["solves"]:
                z.setdefault("solver_gap", z["gap"] if z["incumbent"] else None)
                z["gap"] = relative_gap(z.get("objective"), z.get("bound"))
        write_json(f, x)
    x = read_json(OUT / "results.json")
    for k in ("recovery", "recovery_val"):
        for r in ((x.get(k) or {}).get("policies") or {}).values():
            if "max_gap" in r.get("solver", {}):
                r["solver"]["max_solver_gap"] = r["solver"].pop("max_gap")
    write_json(OUT / "results.json", x)


def pareto(lf, p, nominal, dur, rc, seed, s) -> dict:
    """Sweep the two assumed prices. Every point is a feasible plan evaluated by the simulator."""
    _, _, hub, start, minutes, factor = s
    day = dt.datetime.fromisoformat(start)
    df = lf.filter(pl.col("sched_dep").is_between(day - dt.timedelta(days=1), day + dt.timedelta(days=2))).collect()
    inst = E.build(df, p.codes, nominal, [hub], np.datetime64(start, "m"), minutes, factor, rc["horizon_h"])
    dr, pts = draw(inst, seed), []
    ref = reference(inst, dr, nominal)
    roll = list(np.arange(inst.d_start, inst.d_start + rc["horizon_h"] * 60, rc["replan_every_bins"] * 30.))
    for cancel in (60, 120, 180, 240, 360, 600, 1200):
        for q in (.75, 1.5, 3.):
            fc = CapacityForecast("historical", inst, nominal, dur, 1, seed)
            r = simulate(inst, dr, controller=MilpController(inst, fc, roll, time_limit=30., cancel_cost=cancel,
                                                             queue_cost=q * 15))
            if validate(inst, r):
                raise ValueError("invalid pareto run")
            k = kpis(inst, r, ref)
            pts.append({"cancel_price": cancel, "queue_price": q, **{x: k[x] for x in (
                "delay_min", "excess_delay_min", "cancelled", "airborne_wait_min", "recovery_min", "peak_queue", "p95_delay")}})
    key = ("delay_min", "cancelled", "airborne_wait_min")
    for a in pts:
        a["efficient"] = not any(all(b[k] <= a[k] for k in key) and any(b[k] < a[k] for k in key) for b in pts)
    return {"scenario": s[0], "objectives": key, "points": pts}


def case(lf, day, hub) -> dict:
    """Observed records only: hourly flights, cancellations and delay for the day and its neighbours."""
    d = dt.date.fromisoformat(day)
    lo = dt.datetime.combine(d - dt.timedelta(2), dt.time(9))
    hi = lo + dt.timedelta(days=7)
    df = lf.filter(pl.col("sched_dep").is_between(lo, hi, closed="left")).collect()
    w = df

    def series(x):
        g = x.group_by(((pl.col("sched_dep") - lo).dt.total_hours()).alias("h")).agg(
            n=pl.len(), c=pl.col("cancelled").sum(), d=pl.col("dep_delay").clip(0).mean())
        z = {r["h"]: r for r in g.to_dicts()}
        return {k: [None if z.get(h, {}).get(k) is None else round(float(z[h][k]), 1) for h in range(168)]
                for k in ("n", "c", "d")}

    dd = df.filter(pl.col("sched_dep").is_between(lo + dt.timedelta(days=2), lo + dt.timedelta(days=3), closed="left"))
    top = dd.group_by("origin").agg(n=pl.len(), c=pl.col("cancelled").sum(), d=pl.col("dep_delay").clip(0).mean())
    top = top.filter(pl.col("n") >= 100).sort("c", descending=True).head(8)
    al = w.group_by("carrier").agg(n=pl.len(), c=pl.col("cancelled").sum()).sort("c", descending=True).head(5)
    return {"day": day, "hub": hub, "start_utc": str(lo), "all": series(w),
            "at_hub": series(w.filter(pl.col("origin") == hub)) if hub else None,
            "day_flights": dd.height, "day_cancelled": int(dd["cancelled"].sum()),
            "day_mean_delay": float(dd["dep_delay"].clip(0).mean()), "airports": top.to_dicts(),
            "carriers_week": al.to_dicts()}


def economics():
    """Dollar value of passenger time, from the replay averages just published in results.json."""
    r = read_json(OUT / "results.json")["replay"]
    if r:
        rec = Path("report/results/replay_run.jsonl")
        write_json(OUT / "economic_impact.json", economic_impact.report(r, {
            "source": "web/public/data/results.json, replay", "record": str(rec), "record_sha256": hashlib.sha256(rec.read_bytes()).hexdigest()}))


def benchmark():
    """The 222-event benchmark, from the checked event rows in report/results."""
    cfg = read_json(OUT / "results.json")["config"]
    write_json(OUT / "phase2.json", phase2_benchmark.build(cfg, read_json(OUT / "network.json")["codes"][:cfg["replay"]["hubs"]]))


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--config", default="configs/full.yaml")
    a.add_argument("--run-id", default="full")
    a.add_argument("--skip-scenarios", action="store_true")
    a.add_argument("--results-only", action="store_true", help="refresh results.json from finished stages")
    a.add_argument("--economics-only", action="store_true", help="refresh economic_impact.json and phase2.json")
    a.add_argument("--gaps-only", action="store_true", help="recompute displayed solver gaps in stored files")
    v = a.parse_args()
    if v.economics_only:
        economics()
        return benchmark()
    if v.gaps_only:
        return correct_gaps()
    run = Run(v.config, v.run_id)

    def rep(n):
        f = run.dir / f"{n}.json"
        if not f.exists():
            return None
        x = read_json(f)
        if x["synthetic_fixture"]:
            raise SystemExit("refusing to publish synthetic fixture results")
        return x["result"]

    write_json(OUT / "results.json", {
        "generated": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"), "config": run.cfg,
        "forecast": rep("forecast_final"), "selection": rep("selection"), "recovery": rep("recovery_final"),
        "recovery_val": rep("recovery_val"), "replay": rep("replay_final"), "replay_val": rep("replay_val"),
        "replay_selection": rep("replay_selection"), "loads": rep("loads"), "queue_check": rep("queue_check"), "weather": rep("weather")})
    economics()
    benchmark()
    if v.results_only:
        return
    lf, p = pl.scan_parquet(run.work / "flights.parquet"), run.load("panel")
    net, q = rep("network"), rep("data_quality")
    nominal = E.nominal_capacity(p.moves, p.times < np.datetime64(run.cfg["splits"]["train_end"]))
    ap = airports(lf, p, net, nominal)
    write_json(OUT / "network.json", {
        "airports": ap, "routes": routes(p), "communities": net["communities"], "od": p.od.astype(int).tolist(), "codes": p.codes, "efficiency": net["efficiency"],
        "edges": net["edges"], "ranking": net["ranking"]})
    tot = {k: sum(m[k] for m in q["months"]) for k in ("rows_raw", "rows_clean", "duplicates_removed", "cancelled",
                                                      "diverted", "invalid_schedule_time",
                                                      "arrival_before_departure_removed", "missing_tail")}
    write_json(OUT / "eda.json", {"quality": tot | {"airports": q["airports"], "first": q["first"], "last": q["last"]},
                                  "calendar": calendar(p), **eda(lf)})
    write_json(OUT / "cases.json", {n: case(lf, d, h) for n, d, h in CASES})
    if not v.skip_scenarios:
        dur = E.durations(run.cfg["recovery"]["duration_h"], 4000, run.cfg["seed"])
        for s in SCENARIOS:
            write_json(OUT / "scenarios" / f"{s[0]}.json",
                       scenario(lf, p, nominal, dur, run.cfg["recovery"], run.cfg["seed"], s))
        write_json(OUT / "pareto.json", pareto(lf, p, nominal, dur, run.cfg["recovery"], run.cfg["seed"],
                                               SCENARIOS[0]))


if __name__ == "__main__":
    main()
