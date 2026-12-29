"""The displayed gap uses the displayed plan cost and bound, and the solver's own gap is kept apart."""
import json
from pathlib import Path

import numpy as np
import pytest

from aeroflow.optimization import recovery
from aeroflow.optimization.recovery import relative_gap

SITE = Path("web/public/data")
FILES = sorted((SITE / "scenarios").glob("*.json"))


@pytest.mark.parametrize(("objective", "bound", "gap"), [
    (100., 90., .1), (-100., -110., .1), (100., 100., 0.), (0., 0., 0.), (1e6, 1e6 + 1e-3, 0.),
    (0., -5., None), (100., None, None), (None, 90., None), (100., -np.inf, None), (100., np.nan, None), (100., 120., None)])
def test_relative_gap(objective, bound, gap):
    assert relative_gap(objective, bound) == (None if gap is None else pytest.approx(gap))


def one(cap, **k):
    n = 6
    return recovery.solve(list(range(n)), dict.fromkeys(range(n), 0), np.zeros(n), np.full(n, 2), np.full(n, -1), np.zeros(n, int),
                          np.full(n, -1), np.ones(n, int), np.arange(1., n + 1), np.array([[cap]], float), np.ones(1),
                          np.zeros((1, len(cap))), np.zeros(1), **k)


def test_solve_reports_both_gaps():
    i = one([1] * 8, queue_cost=1e4).info
    assert i["termination"] == "reached_tolerance" and i["solver_gap"] <= i["tolerance"]
    assert i["gap"] == relative_gap(i["objective"], i["bound"])


@pytest.mark.parametrize("gives", ["nothing", "plan without bound"])
def test_a_time_limit_never_reads_as_a_zero_gap(monkeypatch, gives):
    class Out:
        status, message, x, fun = 1, "time limit", None, None
        mip_gap = mip_dual_bound = None

    def stop(c, **_):
        r = Out()
        if gives != "nothing":
            r.x, r.fun, r.mip_gap, r.mip_dual_bound = np.zeros(len(c)), 0., np.inf, -np.inf
        return r
    monkeypatch.setattr(recovery, "milp", stop)
    i = one([1] * 8).info
    assert i["termination"] == "limit_reached" and i["gap"] is None and i["solver_gap"] is None
    assert i["incumbent"] == (gives != "nothing")


@pytest.mark.parametrize("f", FILES, ids=lambda f: f.stem)
def test_stored_gaps_match_stored_costs(f):
    for p in json.loads(f.read_text())["policies"].values():
        for z in p["solves"]:
            assert z["gap"] == pytest.approx(abs(z["objective"] - z["bound"]) / abs(z["objective"]))
            # The solver divides the same difference by a cost without the price of cancelling every flight.
            inner = z["objective"] - 240 * z["flights"]
            assert z["solver_gap"] == pytest.approx(abs(z["objective"] - z["bound"]) / abs(inner), rel=1e-4)
            assert z["solver_gap"] <= .01


def test_report_does_not_claim_one_percent_of_optimal():
    t = Path("report/report.md").read_text()
    assert "1% gap target" not in t and "does not mean the plan cost is within 1% of its optimum" in t
