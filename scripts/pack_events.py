"""Paired values for every test event of Phase 2, plus the policy averages, as short text rows with checksums.

Reads finished episode files only. Nothing is simulated. Run where the run finished:
    python -m scripts.pack_events <work dir> <report dir> <output dir>
events.txt: event, first half hour, half hours at low capacity, cost and passenger delay hours under arrivals first,
then change in cost, passenger delay hours, cancelled passengers and cancelled flights for each plan in PLANS.
core.txt: one JSON row per policy, comparison, duration model and scaling size."""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

PLANS = ["hybrid", "hybrid_1pct", "hybrid_cap0"]
KEYS = ["cost_min", "pax_delay_h", "pax_cancelled", "cancelled"]


def r(x, k=5):
    return x if x is None or isinstance(x, (bool, str)) else [r(v, k) for v in x] if isinstance(x, list) else float(f"{x:.{k}g}") if abs(x) < 10 ** k else round(x)


def events(work):
    out = []
    for f in sorted((work / "p2_test").glob("*__af.json")):
        e = f.name.split("__")[0]
        d = {p: json.loads((work / "p2_test" / f"{e}__{p}.json").read_text()) for p in ["af", *PLANS]}
        m = {p: np.array([np.mean([x[k] for x in d[p]["reps"]]) for k in KEYS]) for p in d}
        assert m["af"][2] == m["af"][3] == 0
        out.append(" ".join(map(str, [e, d["af"]["episode"]["start_bin"], d["af"]["episode"]["low_bins"], round(m["af"][0]), round(m["af"][1]),
                                      *(v for p in PLANS for v in (*(round(z) for z in (m[p] - m["af"])[:3]), f"{m[p][3]:g}"))])))
    return "\n".join(out)


def core(work, rep, ids):
    q = {n: json.loads((rep / f"{n}.json").read_text()) for n in ("p2_final", "p2_val", "p2_duration", "p2_scale", "p2_search", "frozen")}
    F, V = q["p2_final"]["result"], q["p2_val"]["result"]
    assert not q["p2_final"]["synthetic_fixture"]
    old = {f.name.split("__")[0] for f in (work / "replay_test").glob("*.json")}
    one = json.loads(next((work / "p2_test").glob("*__af.json")).read_text())
    rows = [["meta", q["p2_final"]["git_revision"], F["episodes"], F["days"], F["new_airport_episodes"], F["replications"], len(old), len(old & ids),
             min(x[-8:] for x in old), max(x[-8:] for x in old), V["episodes"], V["days"], q["frozen"]["written"], one["reps"][0]["flights"]]]
    for p, x in F["policies"].items():
        a, s = x["versus"].get("af"), x.get("solver")
        rows.append(["p", p, *(r(x["mean"][k]) for k in [*KEYS, "airborne_wait_min", "unfinished", "flights"] if k in x["mean"]),
                     r([a["diff"], *a["ci95"], a["pct"], a["median_pct"], a["better"], a["new_airports_pct"], a["tuned_airports_pct"]]) if a else None,
                     r([s[k] for k in ("solves", "median_s", "max_s", "no_incumbent", "budget_violations")]) if s else None])
    rows += [["d", n, *r([v["cost_min"]["diff"], *v["cost_min"]["ci95"]])] for n, v in F["paired"].items()]
    D = q["p2_duration"]["result"]["test"]
    rows += [["t", n, r(v["all"]["mae"]), r(v["all"]["median_ae"])] for n, v in D["models"].items()]
    S = q["p2_scale"]["result"]
    rows.append(["s", S["episodes"], S["time_limit_s"]])
    rows += [["z", *(r(v[k]) for k in ("airports", "slots", "flights", "binaries", "full_s", "full_found", "split_s", "split_cost_pct"))] for v in S["table"]]
    rows.append(["c", json.dumps(q["p2_search"]["result"]["chosen"], separators=(",", ":"))])
    rows += [["e", k, r(v, 4)] for k, v in F["rmse"].items() if np.isfinite(v)]
    return "\n".join(json.dumps(x, separators=(",", ":")) for x in rows)


def main(work, rep, out="."):
    a = events(Path(work))
    b = core(Path(work), Path(rep), {x.split()[0] for x in a.split("\n")})
    for n, t in (("events.txt", a), ("core.txt", b)):
        (Path(out) / n).write_text(t)
        print(n, len(t), hashlib.sha256(t.encode()).hexdigest())


if __name__ == "__main__":
    main(*sys.argv[1:])
