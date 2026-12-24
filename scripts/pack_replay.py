"""Compact record of the replay results, to six significant digits, with a checksum. Run where the run finished."""
import hashlib
import json
from pathlib import Path

D = Path("runs/full")
KEYS = ["cost_min", "excess_delay_min", "cancelled", "airborne_wait_min", "recovery_min", "p95_wait", "pax_delay_h",
        "pax_cancelled", "pax_late2h", "cargo_exposed_lb"]


def g(x):
    return x if isinstance(x, int | str) or x is None else float(f"{x:.6g}")


def main():
    f, v, s, w = (json.loads((D / f"{n}.json").read_text())["result"]
                  for n in ("replay_final", "replay_val", "replay_selection", "loads"))
    out = [["m", f["episodes"], f["days"], f["replications"], v["episodes"], v["days"]],
           ["c", *(g(v["prices"][k]) for k in ("fcfs", "arrivals_first"))],
           ["b", s["by_accuracy"], s["by_decision"]],
           ["l", g(w["mean_pax"]), g(w["mean_cargo_lb"]), g(w["median_cargo_lb"]), g(w["source_share"]["carrier route month"])]]
    out += [["t", k, g(x)] for k, x in v["price_trials"].items()]
    for p, d in f["policies"].items():
        out += [["p", p, k, g(d[k]["mean"]), g(d[k]["vs_original"]), *map(g, d[k]["ci95"])] for k in KEYS]
        if "solver" in d:
            out.append(["s", p, *map(g, d["solver"].values())])
        out.append(["v", p, g(v["policies"][p]["cost_min"]["mean"]), g(f["wins_vs_arrivals_first"][p])])
    out += [["d", n, k, g(x["diff"]), *map(g, x["ci95"])] for n, z in f["paired"].items() for k, x in z.items()]
    for m, a in f["accuracy"].items():
        out.append(["a", m, *(g(a[k]) for k in ("rmse", "mae", "bias")), a["n"], g(s["accuracy_val"][m]["rmse"])])
        out.append(["r", m, *(round(x, 4) for x in a["rmse_by_lead"])])
    hubs = {}
    for e in f["list"]:
        hubs[e["airport"]] = hubs.get(e["airport"], 0) + 1
    out.append(["h", hubs])
    b = "\n".join(json.dumps(x, separators=(",", ":")) for x in out)
    Path("replay_pack.txt").write_text(b)
    print(len(out), len(b), hashlib.sha256(b.encode()).hexdigest())


if __name__ == "__main__":
    main()
