"""Rebuild run reports from report/results/final_run.jsonl, the compact record of the cluster run.

The file holds every published metric to six significant digits. Usage: python scripts/import_results.py
"""
import hashlib
import json
from pathlib import Path

from aeroflow.io import write_json

SRC, OUT = Path("report/results/final_run.jsonl"), Path("runs/full")
SHA = "6c0f0422ab41e78820bcf66548e82f75e2c2e6dc7e489784388e808fcdfa3415"
REV = "f7586af8eea8eac343e7e89706624ad15cad4f0d"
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
                zip(("solves", "median_s", "max_s", "max_gap", "no_incumbent"), r[3:], strict=True))
        else:
            rec[k]["policies"].setdefault(r[1], {})[r[2]] = {"mean": r[3], "vs_original": r[4], "ci95": r[5:]}
    for name, x in (("forecast_final", fc), ("selection", {"forecast": sel, "policy_selected": policy}),
                    ("recovery_final", rec["F"]), ("recovery_val", rec["V"])):
        write_json(OUT / f"{name}.json", {"synthetic_fixture": False, "run": "full", "git_revision": REV, "result": x})


if __name__ == "__main__":
    main()
