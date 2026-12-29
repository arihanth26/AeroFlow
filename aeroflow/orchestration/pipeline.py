"""Resumable experiment stages. Each stage reads files and writes files."""
from __future__ import annotations

import os
import pickle
import platform
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import polars as pl

from ..io import atomic_bytes, load_config, read_json, store_dir, write_json
from . import phase2, replay
from .status import Status, git_rev

STAGES = ["data", "panel", "weather", "network", "tabular", "gnn", "queue_check", "recovery", "select", "final",
          *replay.STAGES, *phase2.STAGES]


class Run:
    def __init__(self, cfg_path: str, run_id: str | None = None):
        self.cfg = load_config(cfg_path)
        self.dir = Path("runs") / (run_id or self.cfg["name"])
        self.dir.mkdir(parents=True, exist_ok=True)
        write_json(self.dir / "config.json", self.cfg)
        self.work = store_dir() / "runs" / self.dir.name
        self.work.mkdir(parents=True, exist_ok=True)
        self.synthetic = self.cfg["data"]["source"] == "fixture"

    # storage helpers
    def save(self, name, obj):
        atomic_bytes(self.work / f"{name}.pkl", pickle.dumps(obj, protocol=5))

    def load(self, name):
        return pickle.loads((self.work / f"{name}.pkl").read_bytes())   # only files this run wrote

    def report(self, name, obj):
        write_json(self.dir / f"{name}.json", {"synthetic_fixture": self.synthetic, "run": self.dir.name,
                                               "git_revision": git_rev(), "result": obj})

    def registry(self, kind, name, seconds, val, note=""):
        write_json(self.dir / "registry" / f"{kind}_{name}.json", {
            "id": f"{kind}_{name}", "git_revision": git_rev(), "config": self.cfg["name"], "seed": self.cfg["seed"],
            "hardware": f"{platform.machine()} {os.cpu_count()} cpu", "seconds": seconds,
            "validation": val, "note": note})

    # stages
    def data(self):
        from ..data import bts, fixture
        from ..data.download import manifest
        df, q = (fixture if self.synthetic else bts).load(self.cfg)
        df.write_parquet(self.work / "flights.parquet")
        self.report("data_quality", {"months": q, "rows": df.height, "airports": df["origin"].n_unique(),
                                     "first": str(df["sched_dep"].min()), "last": str(df["sched_dep"].max()),
                                     "sources": manifest(store_dir() / "raw_bts")})

    def flights(self):
        return pl.read_parquet(self.work / "flights.parquet")

    def panel(self):
        import datetime as dt

        from ..features import panel as P
        df = self.flights()
        end = self.cfg["splits"]["train_end"]
        codes = P.top_airports(df, self.cfg["data"]["n_airports"], dt.datetime.fromisoformat(end))
        p = P.build(df, codes, end)
        self.save("panel", p)
        self.report("panel", {"airports": codes, "bins": len(p.times), "features": p.names,
                              "max_backlog": float(p.backlog.max())})

    def weather(self):
        from ..data import weather
        p = self.load("panel")
        if self.synthetic:
            self.save("weather", None)
            return
        y0, y1 = self.cfg["data"]["start"][0], self.cfg["data"]["end"][0]
        x, info = weather.panel(p.codes, p.times, range(y0, y1 + 1))
        if info["coverage"] < .5:
            raise ValueError(f"weather coverage only {info['coverage']:.2f}")
        self.save("weather", x)
        self.report("weather", info)

    def network(self):
        from ..graphs import network
        p = self.load("panel")
        self.report("network", network.analyse(p.codes, p.od))

    def _design(self, h):
        from ..forecasting.data import assemble
        s = self.cfg["splits"]
        return assemble(self.load("panel"), self.load("weather"), h, s["train_end"], s["val_end"])

    def tabular(self):
        from ..forecasting import tabular as M
        fc, seed = self.cfg["forecast"], self.cfg["seed"]
        for h in self.cfg["horizons_bins"]:
            if (self.work / f"tab_{h}.pkl").exists():
                continue
            d = self._design(h)
            preds, imp, trials, interval = M.baselines(d, seed), {}, {}, None
            for g in M.GROUPS:
                if g == "lgbm_weather" and "weather" not in d["group"]:
                    continue
                t = time.time()
                r = M.fit_group(d, g, fc, seed)
                for (tgt, sp), v in r["pred"].items():
                    preds[tgt, g, sp] = v
                imp[g] = {k: sorted(zip(r["features"], m.feature_importance("gain").tolist()),
                                    key=lambda z: -z[1])[:25] for k, m in r["models"].items()}
                trials[g] = r["trials"]
                interval = r.get("interval", interval)
                self.registry("lgbm", f"{g}_h{h}", time.time() - t, {k: min(x["score"] for x in v)
                                                                   for k, v in r["trials"].items()})
            self.save(f"tab_{h}", {"pred": preds, "importance": imp, "trials": trials, "interval": interval})

    def gnn(self):
        from ..forecasting import gnn
        p = self.load("panel")
        for h in self.cfg["horizons_bins"]:
            for name, use in (("gnn", True), ("gnn_no_edges", False)):
                if (self.work / f"{name}_{h}.pkl").exists():
                    continue
                r = gnn.train(self._design(h), p, self.cfg["forecast"], self.cfg["seed"],
                              self.work / f"{name}_{h}.pt", use_graph=use)
                self.save(f"{name}_{h}", r)
                self.registry(name, f"h{h}", r["seconds"], {"loss": min(r["history"])}, r["device"])

    def queue_check(self):
        """Compare the simulator with M/M/1 and M/G/1 theory at several utilizations."""
        from ..queueing.analytic import mg1
        from ..simulation.engine import Draws, Instance, simulate
        out = []
        for scv in (1.0, .15):
            for rho in (.5, .7, .85):
                est = []
                for rep in range(12):
                    r = np.random.default_rng(1000 * rep + int(rho * 100))
                    n = 12000
                    t = np.cumsum(r.exponential(2 / rho, n))
                    I = Instance(np.zeros(n, int), np.full(n, -1), t, np.ones(n), np.full(n, -1), np.ones(n),
                                 np.full((1, 4), 30.), ["Q"])
                    z = simulate(I, Draws(np.zeros(n), r.gamma(1 / scv, scv, (n, 2))))
                    est.append(z["wait"][1000:, 0].mean())
                th = mg1(rho / 2, 2., scv)["Wq"]
                se = float(np.std(est, ddof=1) / np.sqrt(len(est)))
                out.append({"rho": rho, "scv": scv, "theory_min": th, "simulated_min": float(np.mean(est)), "se": se,
                            "z": float((np.mean(est) - th) / se)})
        self.report("queue_check", out)
        worst = max(abs(x["z"]) for x in out)
        if worst > 4.5:
            raise ValueError(f"simulator disagrees with queueing theory, z={worst:.1f}")

    def _episodes(self, split):
        from ..simulation import episodes as E
        rc, sp = self.cfg["recovery"], self.cfg["splits"]
        p = self.load("panel")
        nominal = E.nominal_capacity(p.moves, p.times < np.datetime64(sp["train_end"]))
        rng = np.random.default_rng(self.cfg["seed"] + (0 if split == "val" else 1))
        a, b = np.datetime64(sp["train_end"]), np.datetime64(sp["val_end"])
        end = p.times[-1].astype("datetime64[D]") - 2
        lo, hi = (a, b - 2) if split == "val" else (b, end)
        days = np.arange(lo.astype("datetime64[D]"), hi.astype("datetime64[D]"))
        hubs = p.codes[:min(12, len(p.codes))]
        dur = E.durations(rc["duration_h"], 4000, self.cfg["seed"])   # history given to the policies
        real = E.durations(rc["duration_h"], rc["episodes"], self.cfg["seed"] + 77 + (split == "final"))
        eps = []
        for k in range(rc["episodes"]):
            day, hub = days[rng.integers(len(days))], hubs[k % len(hubs)]
            hour = int(rng.integers(12, 19))                          # UTC, US daytime
            eps.append({"id": f"{split}{k:02d}", "airport": hub, "start": day.astype("datetime64[m]") + 60 * hour,
                        "duration": float(np.clip(real[k], 45, 600)),
                        "factor": rc["capacity_factors"][k % len(rc["capacity_factors"])]})
        return p, nominal, dur, eps

    def _recovery(self, split):
        from ..simulation.episodes import build
        rc = self.cfg["recovery"]
        p, nominal, dur, eps = self._episodes(split)
        df = self.flights()
        out = self.work / f"recovery_{split}"
        out.mkdir(exist_ok=True)
        workers = int(os.environ.get("AEROFLOW_WORKERS", rc["workers"]))
        from ..optimization.policies import POLICIES
        jobs = []
        with ProcessPoolExecutor(workers) as ex:
            for e in eps:
                todo = [n for n in POLICIES if not (out / f"{e['id']}_{n}.json").exists()]
                if not todo:
                    continue
                inst = build(df, p.codes, nominal, [e["airport"]], e["start"], e["duration"], e["factor"],
                             rc["horizon_h"])
                for n in todo:
                    jobs.append(ex.submit(evaluate, inst, n, nominal, dur, rc, self.cfg["seed"], e, str(out)))
            for j in as_completed(jobs):
                j.result()
        rows = [read_json(f) for f in sorted(out.glob("*.json"))]
        self.report(f"recovery_{split}", summarise(rows))

    def recovery(self):
        self._recovery("val")

    def select(self):
        """Model and policy choice from validation only. The test split is not read."""
        from ..forecasting import tabular as M
        from ..forecasting.data import flat
        res = {"forecast": {}}
        for h in self.cfg["horizons_bins"]:
            d, pred = self._design(h), self._preds(h)
            res["forecast"][h] = {}
            for tgt in ("delay", "congested"):
                _, y, (t, _) = flat(d, "val", tgt)
                sel = t >= np.median(np.unique(t))
                sc = {m: M.score(tgt, y[sel], v[sel]) for (g, m, s), v in pred.items() if g == tgt and s == "val"}
                key = "mae" if tgt == "delay" else "brier"
                res["forecast"][h][tgt] = {"scores": sc, "selected": min(sc, key=lambda m: sc[m][key])}
        pol = read_json(self.dir / "recovery_val.json")["result"]["policies"]
        res["policy_selected"] = min((k for k in pol if k != "milp_oracle"), key=lambda k: pol[k]["cost_min"]["mean"])
        self.report("selection", res)

    def _preds(self, h):
        pred = dict(self.load(f"tab_{h}")["pred"])
        for n in ("gnn", "gnn_no_edges"):
            for (tgt, s), v in self.load(f"{n}_{h}")["pred"].items():
                pred[tgt, n, s] = v
        return pred

    def final(self):
        """One evaluation on the held-out period, after selection is frozen."""
        from ..forecasting import metrics
        from ..forecasting import tabular as M
        from ..forecasting.data import flat
        sel = read_json(self.dir / "selection.json")["result"]
        out = {}
        p = self.load("panel")
        for h in self.cfg["horizons_bins"]:
            d, pred, out[h] = self._design(h), self._preds(h), {}
            for tgt in ("delay", "congested"):
                _, y, (t, _) = flat(d, "test", tgt)
                days = p.times[t].astype("datetime64[D]")
                P_ = {m: v for (g, m, s), v in pred.items() if g == tgt and s == "test"}

                def loss(m, y=y, P_=P_, tgt=tgt):
                    return np.abs(y - P_[m]) if tgt == "delay" else (y - P_[m]) ** 2
                ab = {}
                for a, b in (("lgbm_graph", "lgbm_weather"), ("lgbm_graph", "lgbm_temporal"),
                             ("gnn", "gnn_no_edges"), ("gnn", "lgbm_graph"), ("lgbm_temporal", "historical")):
                    if a in P_ and b in P_:
                        ab[f"{a} minus {b}"] = metrics.paired_blocks(loss(a), loss(b), days)
                out[h][tgt] = {"scores": {m: M.score(tgt, y, v) for m, v in P_.items()},
                               "selected_on_validation": sel["forecast"][str(h)][tgt]["selected"], "paired": ab}
                if tgt == "delay":
                    iv = self.load(f"tab_{h}")["interval"]
                    out[h]["interval90"] = {
                        "coverage": float(((y >= iv["lo"]) & (y <= iv["hi"])).mean()),
                        "coverage_uncalibrated": float(((y >= iv["raw_lo"]) & (y <= iv["raw_hi"])).mean()),
                        "mean_width": float((iv["hi"] - iv["lo"]).mean())}
        self.report("forecast_final", out)
        self._recovery("final")


def evaluate(inst, name, nominal, dur, rc, seed, e, out):
    """One policy on one episode over all Monte Carlo replications."""
    from ..optimization.policies import make
    from ..simulation.engine import draw, kpis, reference, simulate, validate
    t, reps, solves, bad = time.time(), [], [], []
    # The MILP is replanned per replication, so its count is reduced and recorded.
    n = rc["mc_reps"] if not name.startswith("milp") else max(2, rc["mc_reps"] // 10)
    for k in range(n):
        disc, ctl = make(name, inst, nominal, dur, rc, seed + k)
        dr = draw(inst, seed + 7919 * k)
        r = simulate(inst, dr, disc, ctl)
        bad += validate(inst, r)
        reps.append(kpis(inst, r, reference(inst, dr, nominal)))
        solves += getattr(ctl, "solves", [])
    if bad:
        raise ValueError(f"{name} {e['id']}: {bad[:3]}")
    write_json(Path(out) / f"{e['id']}_{name}.json", {
        "episode": e, "policy": name, "reps": reps, "solves": solves, "seconds": time.time() - t})


def summarise(rows) -> dict:
    """Episode-level means and paired bootstrap against the original schedule, on shared seeds."""
    keys = ["cost_min", "delay_min", "excess_delay_min", "cancelled", "queue_wait_min", "airborne_wait_min", "p95_wait", "peak_queue",
            "recovery_min", "p95_delay", "unfinished"]
    eps = sorted({r["episode"]["id"] for r in rows})
    by = {(r["episode"]["id"], r["policy"]): r for r in rows}
    names = list(dict.fromkeys(r["policy"] for r in rows))
    m = min(len(r["reps"]) for r in rows)        # the seeds every policy has in common
    val = {(p, k): np.array([np.mean([x[k] for x in by[e, p]["reps"][:m]]) for e in eps]) for p in names for k in keys}
    rng = np.random.default_rng(0)
    bs = rng.integers(0, len(eps), (4000, len(eps)))
    out = {}
    for p in names:
        out[p] = {k: {"mean": float(val[p, k].mean()),
                      "vs_original": float((val[p, k] - val["original_fcfs", k]).mean()),
                      "ci95": np.quantile((val[p, k] - val["original_fcfs", k])[bs].mean(1), [.025, .975]).tolist()}
                  for k in keys}
        s = [z for e in eps for z in by[e, p]["solves"] if "seconds" in z]
        if s:
            out[p]["solver"] = {"solves": len(s), "median_s": float(np.median([z["seconds"] for z in s])),
                                "max_s": float(max(z["seconds"] for z in s)),
                                "max_solver_gap": max((z["solver_gap"] for z in s if z.get("solver_gap") is not None), default=None),
                                "no_incumbent": sum(not z["incumbent"] for z in s)}
    return {"episodes": len(eps), "shared_replications": m, "policies": out}


def execute(cfg_path, stages=None, run_id=None) -> bool:
    run = Run(cfg_path, run_id)
    st = Status(run.dir, STAGES)
    ok = True
    for s in STAGES:
        if (stages and s not in stages) or st.done(s):
            continue
        extra = next((m for m in (replay, phase2) if s in m.STAGES), None)
        good = st.run(s, (lambda s=s, m=extra: getattr(m, s)(run)) if extra else getattr(run, s))
        ok &= good
        if not good and s in ("data", "panel", "weather"):
            break                                  # later stages cannot run without these
    return ok
