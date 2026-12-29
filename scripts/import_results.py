"""Rebuild run reports from report/results, the compact records of the cluster runs.

final_run.jsonl is the first round and replay_run.jsonl the replays of real capacity losses. They hold every published metric to six significant digits. Usage: python scripts/import_results.py
"""
import hashlib
import json
from pathlib import Path

from aeroflow.io import write_json

SRC, OUT = Path("report/results/final_run.jsonl"), Path("runs/full")
SHA = "6c0f0422ab41e78820bcf66548e82f75e2c2e6dc7e489784388e808fcdfa3415"
REV = "f7586af8eea8eac343e7e89706624ad15cad4f0d"
REPLAY, REPLAY_SHA = Path("report/results/replay_run.jsonl"), "e4244db6c189c70d82ccf8583b99f6ae33f423ec839404809235891b4de56c29"
REPLAY_REV = "c6b0149"
M = {"delay": ["mae", "rmse", "medae", "r2"], "congested": ["brier", "ece", "pr_auc", "roc_auc", "prevalence", "f1"]}


def main():
    raw = SRC.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise SystemExit("final_run.jsonl does not match the checksum computed on the cluster")
    fc, sel, rec = {}, {}, {"F": {"policies": {}}, "V": {"policies": {}}}
    for r in map(json.loads, raw.decode().split("\n")):
        k = r[0]
        if k == "n":
            fc.setdefault(r[1], {})[r[2]] = {"scores": {}, "paired": {}, "selected_on_validation": r[3], "n": r[4]}
            sel.setdefault(r[1], {})[r[2]] = {"selected": r[3]}
        elif k == "s":
            fc[r[1]][r[2]]["scores"][r[3]] = dict(zip(M[r[2]], r[4:], strict=True))
        elif k == "p":
            fc[r[1]][r[2]]["paired"][r[3]] = {"diff": r[4], "ci95": r[5:]}
        elif k == "i":
            fc[r[1]]["interval90"] = dict(zip(("coverage", "coverage_uncalibrated", "mean_width"), r[2:], strict=True))
        elif isinstance(r[1], int):
            rec[k].update(episodes=r[1], shared_replications=r[2])
            policy = r[3]
        elif r[2] == "solver":
            rec[k]["policies"].setdefault(r[1], {})["solver"] = dict(
                zip(("solves", "median_s", "max_s", "max_solver_gap", "no_incumbent"), r[3:], strict=True))
        else:
            rec[k]["policies"].setdefault(r[1], {})[r[2]] = {"mean": r[3], "vs_original": r[4], "ci95": r[5:]}
    for name, x in (("forecast_final", fc), ("selection", {"forecast": sel, "policy_selected": policy}),
                    ("recovery_final", rec["F"]), ("recovery_val", rec["V"])):
        write_json(OUT / f"{name}.json", {"synthetic_fixture": False, "run": "full", "git_revision": REV, "result": x})


def replay():
    raw = REPLAY.read_bytes()
    if hashlib.sha256(raw).hexdigest() != REPLAY_SHA:
        raise SystemExit("replay_run.jsonl does not match the checksum computed on the cluster")
    f, v = {"policies": {}, "paired": {}, "accuracy": {}, "wins_vs_arrivals_first": {}}, {"policies": {}, "price_trials": {}}
    sel, load = {"accuracy_val": {}}, {}
    for k, *r in map(json.loads, raw.decode().split("\n")):
        if k == "m":
            f.update(zip(("episodes", "days", "replications"), r[:3], strict=True))
            v.update(episodes=r[3], days=r[4])
        elif k == "c":
            v["prices"] = {"fcfs": r[0], "arrivals_first": r[1]}
        elif k == "b":
            sel.update(by_accuracy=r[0], by_decision=r[1])
        elif k == "l":
            load = dict(zip(("mean_pax", "mean_cargo_lb", "median_cargo_lb", "matched_by_carrier_route_month"), r, strict=True))
        elif k == "t":
            v["price_trials"][r[0]] = r[1]
        elif k == "p":
            f["policies"].setdefault(r[0], {})[r[1]] = {"mean": r[2], "vs_original": r[3], "ci95": r[4:]}
        elif k == "s":
            f["policies"][r[0]]["solver"] = dict(zip(("solves", "median_s", "max_s", "no_incumbent"), r[1:], strict=True))
        elif k == "v":
            v["policies"][r[0]] = {"cost_min": {"mean": r[1]}}
            f["wins_vs_arrivals_first"][r[0]] = r[2]
        elif k == "d":
            f["paired"].setdefault(r[0], {})[r[1]] = {"diff": r[2], "ci95": r[3:]}
        elif k == "a":
            f["accuracy"][r[0]] = dict(zip(("rmse", "mae", "bias", "n"), r[1:5], strict=True))
            sel["accuracy_val"][r[0]] = {"rmse": r[5]}
        elif k == "r":
            f["accuracy"][r[0]]["rmse_by_lead"] = r[1:]
        else:
            f["airports"] = r[0]
    for name, x in (("replay_final", f), ("replay_val", v), ("replay_selection", sel), ("loads", load)):
        write_json(OUT / f"{name}.json", {"synthetic_fixture": False, "run": "full", "git_revision": REPLAY_REV, "result": x})


if __name__ == "__main__":
    main()
    replay()
