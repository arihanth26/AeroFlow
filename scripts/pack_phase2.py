"""Phase 2 results as compact rows with a checksum. Run where the run finished.

Usage: python -m scripts.pack_phase2 [run id] [output]. Full reports stay in runs/<run id>/."""
import hashlib
import json
import sys
from pathlib import Path

MEAN = ["cost_min", "excess_delay_min", "matched_excess_min", "removed_ref_delay_min", "cancelled", "cancelled_affected", "affected",
        "unfinished", "airborne_wait_min", "hold_min", "pax_delay_h", "pax_cancelled", "pax_late2h", "cargo_tonne_h", "cargo_cancelled_t",
        "peak_queue", "p99_wait", "max_delay"]
REC = ["hub_queue", "backlog", "network", "service", "delay"]
VS = ["diff", "pct", "median_pct", "better", "worse", "worst_pct", "new_airports_pct", "tuned_airports_pct"]


def g(x):
    if isinstance(x, dict):
        return {k: g(v) for k, v in x.items()}
    if isinstance(x, list):
        return [g(v) for v in x]
    return x if isinstance(x, bool | int | str) or x is None else int(round(x)) if abs(x) >= 1000 else float(f"{x:.4g}")


def policies(tag, d, full):
    out = [[tag, d["episodes"], d["days"], d["new_airport_episodes"], d["replications"]]]
    for p, x in d["policies"].items():
        m = [x["mean"].get(k) for k in (MEAN if full else ["cost_min", "excess_delay_min", "cancelled", "airborne_wait_min"])]
        row = [tag + "m", p, *m]
        out.append(row)
        if full:
            out.append([tag + "s", p, {k: v for k, v in x["spec"].items() if v is not None}])
            out.append([tag + "c", p, *x["cost"].values(), *(v for r in REC for v in x["recovery"][r].values())])
            out += [[tag + "v", p, q, *(v[k] for k in VS), *v["ci95"], *v["excess_ci95"]] for q, v in x["versus"].items()]
            if "solver" in x:
                out.append([tag + "t", p, *x["solver"].values()])
    out += [[tag + "p", n, *(z for v in d["paired"][n].values() for z in (v["diff"], *v["ci95"]))] for n in d["paired"]]
    return out + ([[tag + "w", k, v] for k, v in d["prices"].items()] if full else [])


def main(run="full", out="phase2_pack.txt"):
    d = {}
    for n in ("p2_duration", "p2_val", "p2_search", "p2_scale", "p2_final"):
        r = json.loads((Path("runs") / run / f"{n}.json").read_text())
        assert not r["synthetic_fixture"] or run == "fixture", "synthetic results are never packed for publication"
        d[n] = r["result"]
        d["rev"] = r["git_revision"]
    q = d["p2_search"]
    rows = [["rev", d["rev"]], ["dur", d["p2_duration"]], ["scale", d["p2_scale"]], ["search", {k: v for k, v in q.items() if k != "rounds"}]]
    rows += [["round", *(r[k] for k in ("track", "round", "from", "to", "gain", "kept")), len(r["trials"])] for r in q["rounds"]]
    rows += policies("V", d["p2_val"], False) + policies("F", d["p2_final"], True) + [["rmse", d["p2_final"]["rmse"]]]
    text = "\n".join(json.dumps(g(r), separators=(",", ":")) for r in rows)
    Path(out).write_text(text)
    print(len(rows), len(text), hashlib.sha256(text.encode()).hexdigest())


if __name__ == "__main__":
    main(*sys.argv[1:])
