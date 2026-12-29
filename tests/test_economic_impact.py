import hashlib
import itertools
import json
from pathlib import Path

import pytest

from aeroflow.evaluation import economic_impact as E

D = Path("web/public/data")


def test_passenger_hours_become_dollars():
    r = E.impact(100, 90, 0, 0)
    assert r["gross_usd"] == r["net_usd"] == pytest.approx(10 * 60.22) and r["cancellation_usd"] == 0


def test_cancellation_burden_is_hours_times_movements_times_value():
    assert E.impact(0, 0, 5, 8, value=50, burden_h=4)["cancellation_usd"] == pytest.approx(3 * 4 * 50)


def test_units_are_passenger_hours_not_minutes():
    assert E.SOURCE["unit"] == "USD per passenger-hour" and E.BURDEN_H * 60 == 240 and E.SOURCE["price_year"] == 2023


@pytest.mark.parametrize("saved,cancelled,sign", [(100, 10, 1), (40, 10, 0), (10, 10, -1), (-5, 0, -1), (0, 0, 0)])
def test_sign_is_kept(saved, cancelled, sign):
    net = E.impact(1000, 1000 - saved, 0, cancelled, value=1)["net_usd"]
    assert (net > 0) - (net < 0) == sign


def test_fewer_cancellations_add_benefit():
    r = E.impact(100, 90, 20, 10, value=1)
    assert r["cancellation_usd"] == -40 and r["net_usd"] == 50 and r["break_even_h"] is None


@pytest.mark.parametrize("bad", [None, float("nan"), float("inf")])
def test_missing_passenger_data_is_refused(bad):
    with pytest.raises(ValueError, match="n_opt"):
        E.impact(1, 1, 1, bad)


def test_break_even():
    r = E.impact(1000, 100, 0, 100)
    assert r["break_even_h"] == 9 and E.impact(1000, 100, 0, 100, burden_h=9)["net_usd"] == pytest.approx(0)
    assert E.break_even(10, 0) is None and E.break_even(-10, 5) is None and E.break_even(-10, -5) is None


def test_sensitivity_falls_with_burden_and_scales_with_value():
    s = E.sensitivity(1000, 100, 0, 100)
    assert [r["burden_h"] for r in s] == [2, 4, 6, 8, 10, 12]
    assert all(a["central_usd"] > b["central_usd"] for a, b in itertools.pairwise(s)) and s[-1]["central_usd"] < 0
    assert s[0]["high_usd"] / s[0]["low_usd"] == pytest.approx(74.53 / 49.73)


def test_cancelled_passengers_are_not_already_in_delay_hours():
    """The simulator must give cancelled flights zero delay hours, or the burden would count them twice."""
    from types import SimpleNamespace as N

    import numpy as np

    from aeroflow.simulation.engine import kpis
    i = N(sched=np.zeros(2), dur=np.full(2, 60.), weight=np.ones(2), pax=np.array([100., 50.]), cargo=np.zeros(2),
          disrupted=[], d_start=0)
    ref = {"arr": np.full(2, 60.)}
    r = {"status": np.array(["arrived", "cancelled"]), "arr": np.array([180., 999.]), "wait": np.zeros((2, 2))}
    k = kpis(i, r, ref)
    assert k["pax_delay_h"] == 200 and k["pax_cancelled"] == 50


def test_strategy_costs_agree_with_the_comparisons():
    x = json.loads((D / "economic_impact.json").read_text())
    s = x["strategies"]
    for c in x["comparisons"]:
        assert s[c["baseline"]]["cost_usd"] - s[c["optimized"]]["cost_usd"] == pytest.approx(c["net_usd"])
    assert s["original_fcfs"]["vs_original_usd"] == 0 and s["arrivals_first"]["vs_original_usd"] > 0


def test_published_file_matches_the_results():
    x, raw = json.loads((D / "economic_impact.json").read_text()), json.loads((D / "results.json").read_text())["replay"]
    assert x == E.report(raw, x["dataset"])
    assert x["dataset"]["record_sha256"] == hashlib.sha256(Path("report/results/replay_run.jsonl").read_bytes()).hexdigest()
    c = x["comparisons"][0]
    assert (c["optimized"], c["baseline"]) == ("opt_gnn", "arrivals_first")
    for c in x["comparisons"]:       # policy averages must agree with the paired differences published separately
        d = raw["paired"].get(f"{c['optimized']} minus {c['baseline']}")
        if d:
            assert c["delay_hours_avoided"] == pytest.approx(-d["pax_delay_h"]["diff"], abs=2)
            assert c["extra_cancelled_movements"] == pytest.approx(d["pax_cancelled"]["diff"], abs=.2)


def test_documents_show_the_same_amounts():
    old = json.loads((D / "economic_impact.json").read_text())["comparisons"][0]["net_usd"]
    new = [p["net_usd"] for p in json.loads((D / "phase2.json").read_text())["plans"].values()]
    for f in ("README.md", "report/report.md"):
        for x in (old, *new):
            assert f"{x / 1e6:,.2f} million" in Path(f).read_text(), (f, x)


def test_no_unsupported_financial_claims():
    files = [Path("README.md"), Path("report/report.md"), *Path("web/src").glob("*.ts*")]
    bad = ("airline savings", "realized financial", "revenue generated", "verified monetary", "annual industry", "airline profit")
    assert [(f.name, b) for f in files for b in bad if b in f.read_text().lower()] == []
