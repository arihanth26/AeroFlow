import math

import numpy as np
import pytest

from aeroflow.optimization.policies import POLICIES, make
from aeroflow.optimization.recovery import solve
from aeroflow.queueing.analytic import mg1, mmc, mmc_wait_quantile
from aeroflow.simulation.engine import (
    Draws,
    Instance,
    arrivals_first,
    draw,
    kpis,
    recovery_time,
    reference,
    simulate,
    validate,
)
from aeroflow.simulation.episodes import durations

RC = {"replan_every_bins": 4, "horizon_h": 8, "time_limit_s": 20, "n_scenarios": 6}


def test_mmc_reference_values():
    r = mmc(.8, 1.)
    assert r["Wq"] == pytest.approx(4.) and r["Lq"] == pytest.approx(3.2) and r["L"] == pytest.approx(.8 * r["W"])
    # Erlang C with offered load 2 on 3 servers is 4/9.
    assert mmc(2., 1., 3)["p_wait"] == pytest.approx(4 / 9)
    assert mg1(.8, 1., 1.)["Wq"] == pytest.approx(4.)
    assert mmc_wait_quantile(.8, 1., 1, .95) == pytest.approx(math.log(16) / .2)


def test_unstable_queue_has_no_finite_wait():
    assert mmc(1., 1.)["Wq"] is None and mg1(2., 1., 1.)["Wq"] is None and mmc_wait_quantile(3, 1, 2, .9) is None


def single(times, cap=60., **k):
    n = len(times)
    return Instance(np.zeros(n, int), np.full(n, -1), np.array(times, float), np.full(n, 60.), np.full(n, -1),
                    np.ones(n), np.full((1, 40), cap), ["Q"], **k)


def test_hand_computed_queue_and_closure():
    I = single([0, 0, 0], 30.)                         # two minutes per movement
    r = simulate(I, Draws(np.zeros(3), np.ones((3, 2))))
    assert r["dep"].tolist() == [0, 2, 4]
    I.capacity[0, :4] = 0                              # closed for the first hour
    assert simulate(I, Draws(np.zeros(3), np.ones((3, 2))))["dep"].tolist() == [60, 62, 64]


def test_service_spans_capacity_change():
    I = single([14, 14], 60.)
    I.capacity[0, 1:] = 30
    d = simulate(I, Draws(np.zeros(2), np.full((2, 2), 2.)))["dep"]
    assert d[1] == pytest.approx(17.)                  # one unit by minute 15, one more at half speed


def test_reproducible_and_logged(busy):
    I, _ = busy
    a, b = (simulate(I, draw(I, 3), log=True) for _ in range(2))
    assert a["events"] == b["events"] and a["events"]
    assert all(x[0] <= y[0] for x, y in zip(a["events"], a["events"][1:]))
    assert validate(I, a) == []


def test_arrivals_first_cuts_airborne_wait(busy):
    I, nom = busy
    ref = reference(I, draw(I, 0), nom)
    a, b = (kpis(I, simulate(I, draw(I, 0), d), ref) for d in (arrivals_first, lambda i, k, kind, t: (t,)))
    assert a["airborne_wait_min"] < b["airborne_wait_min"]


@pytest.mark.parametrize("name", POLICIES)
def test_every_policy_is_feasible(busy, name):
    I, nom = busy
    disc, ctl = make(name, I, nom, durations(4, 500, 1), RC, 0)
    r = simulate(I, draw(I, 1), disc, ctl)
    assert validate(I, r) == []
    k = kpis(I, r, reference(I, draw(I, 1), nom))
    assert k["completed"] + k["cancelled"] + k["unfinished"] == k["flights"]


def test_perfect_information_beats_no_action(busy):
    I, nom = busy
    c = {}
    for n in ("original_fcfs", "milp_oracle"):
        disc, ctl = make(n, I, nom, durations(4, 500, 1), RC, 0)
        c[n] = kpis(I, simulate(I, draw(I, 1), disc, ctl), reference(I, draw(I, 1), nom))["cost_min"]
    assert c["milp_oracle"] < c["original_fcfs"]


def test_recovery_is_zero_without_a_disruption(busy):
    I, nom = busy
    dr = draw(I, 0)
    ref = reference(I, dr, nom)
    assert recovery_time(I, ref, ref) == 0 and kpis(I, ref, ref)["excess_delay_min"] == 0
    assert recovery_time(I, simulate(I, dr), ref) > 0


def tiny(cap, weight, nxt=None, first=None, sched=None, gap=None, **k):
    n, cap = len(weight), np.array(cap, float)
    return solve(list(range(n)), first or {i: 0 for i in range(n)}, np.array(sched or [0.] * n),
                 np.array(gap or [2] * n), np.array(nxt or [-1] * n), np.zeros(n, int), np.full(n, -1),
                 np.ones(n, int), np.array(weight, float), cap, np.full(len(cap), 1 / len(cap)),
                 np.zeros((1, cap.shape[2])), np.zeros(1), **k)


def test_milp_matches_enumeration():
    """Three flights, one movement per slot: the heaviest goes first, total delay cost known by hand.
    A prohibitive queue cost forces all waiting onto the ground."""
    p = tiny([[[1, 1, 1, 1, 1, 1]]], [1, 3, 2], queue_cost=1e4, gap=[2, 2, 2])
    assert p.slot == {1: 0, 2: 1, 0: 2}
    f = lambda d: d + d * d / 480
    assert p.info["objective"] == pytest.approx(2 * f(15) + f(30), rel=1e-6)


def test_milp_rotation_and_closure():
    p = tiny([[[0, 0, 0, 1, 1, 1, 1, 1]]], [1, 1], nxt=[1, -1], first={0: 0, 1: 2}, sched=[0., 30.], queue_cost=1e4)
    assert p.slot[0] == 3 and p.slot[1] >= 5


def test_milp_cancels_when_capacity_never_returns():
    p = tiny([[[0] * 40]], [1.], window=30, cancel_cost=100.)
    assert p.cancel == [0]
