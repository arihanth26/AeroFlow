"""Index and check the research archive in research-archive/.

python scripts/archive.py index    write MANIFEST.json and CHECKSUMS.sha256 from records.json
python scripts/archive.py verify   check every archive and every file inside it, and compare with published results
"""
from __future__ import annotations

import hashlib
import io
import json
import sys
import tarfile
from pathlib import Path

import numpy as np

ROOT = Path("research-archive")
SETUP = "Needs the public source data. See README.md, section Reproduce."
ABOUT = {   # archive: (what it holds, phase, experiment, command that produces it again)
    "phase1/reports.tar.xz": ("Phase 1 reports: forecasting scores, 24-event and 100-event results, data quality, configuration, stages", "1", "all", "make reproduce"),
    "phase1/recovery_final.tar.xz": ("24 simulated test disruptions, 11 policies, every replication and solver record", "1", "recovery_final", "make reproduce"),
    "phase1/recovery_val.tar.xz": ("24 simulated validation disruptions, used to choose the policy", "1", "recovery_val", "make reproduce"),
    "phase1/replay_test.tar.xz": ("100 historical events, 13 policies, every replication", "1", "replay_final", "bash slurm/submit_replay.sh"),
    "phase1/replay_val.tar.xz": ("72 validation events, used to choose the forecaster", "1", "replay_val", "bash slurm/submit_replay.sh"),
    "phase2/reports.tar.xz": ("Phase 2 reports: 222-event results with intervals, frozen policies, duration forecasts, scaling, configuration", "2", "all", "bash slurm/submit_phase2.sh"),
    "phase2/p2_test.tar.xz": ("222 historical events, 35 policies, both replications, per-solve records", "2", "p2_final", "bash slurm/submit_phase2.sh"),
    "phase2/p2_val.tar.xz": ("Validation events for the final candidates", "2", "p2_val", "bash slurm/submit_phase2.sh"),
    "phase2/p2_search.tar.xz": ("Validation search over prices, limits and forecasts", "2", "p2_search", "bash slurm/submit_phase2.sh"),
    "phase2/p2_scale.tar.xz": ("Network splitting against solving the whole problem, by size", "2", "p2_scale", "bash slurm/submit_phase2.sh"),
    "models/forecasts.tar.xz": ("Capacity and duration forecasts used by every optimizer, as arrays", "1 and 2", "capacity and duration models", "bash slurm/submit_replay.sh"),
    "models/forecasts_by_seed.tar.xz": ("Graph network forecasts for each of the five random seeds, with and without edges", "1", "capacity models", "bash slurm/submit_replay.sh"),
    "environment/logs.tar.xz": ("Job logs, extracted summaries and records of the passenger data download", "1 and 2", "all", "not applicable")}
sha = lambda b: hashlib.sha256(b).hexdigest()


def about(p):
    if p.startswith("phase1/replay_price_"):
        rule, price = p.removeprefix("phase1/replay_price_").removesuffix(".tar.xz").rsplit("_", 1)
        return f"Validation of a waiting price of {price} with the rule {rule}", "1", "waiting price", "bash slurm/submit_replay.sh"
    return ABOUT[p]


def members(p: Path) -> dict[str, bytes]:
    with tarfile.open(p, "r:xz") as t:
        return {m.name: t.extractfile(m).read() for m in t if m.isfile()}


def index():
    rec = json.loads((ROOT / "records.json").read_text())
    rows = []
    for r in rec["archives"]:
        what, phase, exp, cmd = about(r["path"])
        rows.append({"name": Path(r["path"]).name.removesuffix(".tar.xz"), "contents": what, "original_source": f"PACE ICE, {r['source']}",
                     "archive_location": f"research-archive/{r['path']}", "files": r["files"], "bytes": r["bytes"],
                     "unpacked_bytes": r["unpacked_bytes"], "sha256": r["sha256"], "research_phase": phase, "experiment": exp,
                     "reproduce": {"command": cmd, "note": SETUP}} | ({"original_pickle_sha256": r["pickles"]} if "pickles" in r else {}))
    (ROOT / "MANIFEST.json").write_text(json.dumps({
        "archives": rows, "total_archives": len(rows), "total_files": sum(r["files"] for r in rows), "total_bytes": sum(r["bytes"] for r in rows),
        "files_with_account_names_removed": rec["redacted_files"], "left_out_because_rebuilt_from_public_data": rec["not_packed"]}, indent=1) + "\n")
    skip = {"CHECKSUMS.sha256"}
    fs = sorted(f for f in ROOT.rglob("*") if f.is_file() and f.name not in skip)
    (ROOT / "CHECKSUMS.sha256").write_text("".join(f"{sha(f.read_bytes())}  {f.relative_to(ROOT)}\n" for f in fs))
    print(len(rows), "archives,", sum(r["files"] for r in rows), "files,", sum(r["bytes"] for r in rows), "bytes")


def verify():
    listed = dict(reversed(x.split("  ", 1)) for x in (ROOT / "CHECKSUMS.sha256").read_text().splitlines())
    here = {str(f.relative_to(ROOT)) for f in ROOT.rglob("*") if f.is_file()} - {"CHECKSUMS.sha256"}
    assert here == set(listed), here ^ set(listed)
    assert all(sha((ROOT / k).read_bytes()) == v for k, v in listed.items())
    n, got = 0, {}
    for a in json.loads((ROOT / "MANIFEST.json").read_text())["archives"]:
        p = Path(a["archive_location"])
        m = members(p)
        sums = dict(reversed(x.split("  ", 1)) for x in m.pop("SHA256SUMS").decode().splitlines())
        assert sums.keys() == m.keys() and all(sha(m[k]) == v for k, v in sums.items()) and len(m) == a["files"], p
        n, got[a["name"]] = n + len(m), m
    print(f"ok {len(listed)} files match, and {n} files inside the archives match")
    for name in ("forecasts", "forecasts_by_seed"):
        for k, b in got[name].items():
            z = np.load(io.BytesIO(b), allow_pickle=False)
            assert z.files and all(z[f].size for f in z.files), k
    print("ok every stored forecast loads")
    for key, name in (("replay_test", "100-event"), ("p2_test", "222-event"), ("recovery_final", "24-event")):
        r = [json.loads(b) for b in got[key].values()]
        e = {x["episode"]["id"] for x in r}
        assert len(r) == len(e) * len({x["policy"] for x in r}) and all(x["reps"] for x in r)
        k = " or ".join(map(str, sorted({len(x["reps"]) for x in r})))
        print(f"ok {name}: {len(e)} events, {len({x['policy'] for x in r})} policies, {k} replications each")
        if key == "p2_test":
            headline(r)


def headline(rows):
    """Recompute the published 222-event cost reductions from the restored replications."""
    pub = json.loads(Path("web/public/data/phase2.json").read_text())["plans"]
    by = {(x["episode"]["id"], x["policy"]): np.mean([y["cost_min"] for y in x["reps"]]) for x in rows}
    ids = sorted({k[0] for k in by})
    base = np.array([by[i, "af"] for i in ids])
    for p, v in pub.items():
        c = np.array([by[i, p] for i in ids])
        pct, win = 100 * (c.sum() / base.sum() - 1), (c < base).mean()
        assert abs(pct - v["aggregate_pct"]["value"]) < .01 and abs(win - v["wins"]["value"]) < 1e-3, (p, pct, v["aggregate_pct"], win)
        print(f"ok {p}: {pct:.1f}% cost, {100 * win:.0f}% won, the same as published")


if __name__ == "__main__":
    {"index": index, "verify": verify}[sys.argv[1]]()
