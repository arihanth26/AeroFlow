"""The website must show what the simulator recorded."""
import json
from pathlib import Path

import numpy as np
import pytest

D = Path("web/public/data")
F = sorted((D / "scenarios").glob("*.json"))


@pytest.mark.parametrize("path", F, ids=lambda p: p.stem)
def test_displayed_queue_equals_recorded_queue(path):
    s = json.loads(path.read_text())
    fl = s["flights"]
    o, d = (np.array([f[k] == s["hub"] for f in fl]) for k in "od")
    for name, r in s["policies"].items():
        ad, dep, aa, arr = (np.array([np.nan if v is None else v for v in r[k]])
                            for k in ("asked_dep", "dep", "asked_arr", "arr"))
        for i in range(0, 240, 7):
            t = i * 5
            shown = (o & (ad <= t) & (dep > t)).sum() + (d & (aa <= t) & (arr > t)).sum()
            # Published times are rounded to 0.1 minute, so events at the sample instant may differ.
            near = sum((np.abs(x - t) <= .11).sum() for x in (ad[o], dep[o], aa[d], arr[d]))
            assert abs(shown - r["queue5"][i]) <= near, (name, t)


@pytest.mark.parametrize("path", F, ids=lambda p: p.stem)
def test_displayed_plan_is_feasible(path):
    s = json.loads(path.read_text())
    for r in s["policies"].values():
        assert len(r["cancelled"]) == r["kpis"]["cancelled"]
        for i, f in enumerate(s["flights"]):
            if r["dep"][i] is None:
                continue
            assert r["dep"][i] >= f["s"] - .11 and r["asked_arr"][i] - r["dep"][i] >= f["b"] - .21
            if f["p"] >= 0:
                assert r["dep"][i] >= r["arr"][f["p"]] + 30 - .21


def test_published_results_are_real():
    r = json.loads((D / "results.json").read_text())
    assert r["config"]["data"]["source"] == "bts"


def test_no_em_dashes_in_authored_text():
    files = [*Path().glob("*.md"), *Path("report").glob("*.md"), *Path("docs").glob("*.md"), *Path("web/src").glob("*"),
             *Path("aeroflow").rglob("*.py"), *Path("scripts").glob("*.py"), *Path("slurm").glob("*"), Path("web/index.html")]
    assert [str(f) for f in files if chr(0x2014) in f.read_text()] == []
