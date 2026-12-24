import numpy as np

from aeroflow.forecasting import duration as D
from aeroflow.optimization import decompose, recovery
from aeroflow.optimization.policies import CapacityForecast, MilpController
from aeroflow.simulation import engine as E
from aeroflow.simulation.service import affected, measure, outstanding, settle


def world(n=160, seed=0, factor=.4):
    r = np.random.default_rng(seed)
    o = r.integers(0, 4, n)
    d = (o + r.integers(1, 4, n)) % 4
    s = np.sort(r.uniform(60, 700, n))
    prev, last = np.full(n, -1), {}
    for i in range(n):                                       # some aircraft fly on
        p = last.pop(o[i], None)
        if p is not None and s[p] + 60 + 30 + 20 < s[i]:
            prev[i] = p
        last[d[i]] = i
    cap = np.full((4, 160), 30.)
    cap[0, 12:28] *= factor
    return E.Instance(o, d, s, np.full(n, 60.), prev, np.ones(n), cap, list("ABCD"), turn=30., disrupted=(0,), d_start=180.,
                      pax=np.full(n, 100.), cargo=np.full(n, 10.))


def plan(inst, **k):
    c = MilpController(inst, CapacityForecast("oracle", inst, np.full(4, 30.), [120]), [180., 300.], time_limit=10, quad=0., tail=True, **k)
    r = E.simulate(inst, E.draw(inst, 1), E.arrivals_first, c)
    assert not E.validate(inst, r)
    return r, c


def test_cancellation_limit_is_strict_and_binding():
    inst = world(factor=.05)
    free = (plan(inst, cancel_cost=40.)[0]["status"] == "cancelled").sum()
    assert free > 3
    for b in (0, 2):
        assert (plan(inst, budget=b, cancel_cost=40.)[0]["status"] == "cancelled").sum() <= b


def test_dispatch_rules_only_reorder_and_hub_rules_stay_at_the_hub():
    inst = world()
    dr = E.draw(inst, 0)
    base = E.simulate(inst, dr)
    for rule in (E.arrivals_first_hub, E.greedy_hub, E.head_start, E.adaptive):
        r = E.simulate(inst, dr, rule)
        assert not E.validate(inst, r) and (r["status"] == base["status"]).all()
    i = int(np.nonzero(inst.dest != 0)[0][0])
    assert E.arrivals_first_hub(inst, i, "arr", 5.) == (0, 5.)


def test_delay_is_split_into_matched_flights_and_removed_flights():
    inst = world(factor=.05)
    r, _ = plan(inst, cancel_cost=40.)
    ref = E.reference(inst, E.draw(inst, 1), np.full(4, 30.))
    k, m = E.kpis(inst, r, ref), measure(inst, r, ref, 6)
    assert np.isclose(k["excess_delay_min"], m["matched_excess_min"] - m["removed_ref_delay_min"])
    assert np.isclose(k["cost_min"], m["w_delay"] + m["w_air"] + 240 * m["w_cancel"])
    assert m["rec_service_status"] == 2                      # cancelled demand is never served
    assert affected(inst, 6).sum() <= len(inst.sched)


def test_undisrupted_run_has_no_backlog_beyond_itself():
    inst = world(factor=1.)
    ref = E.reference(inst, E.draw(inst, 1), np.full(4, 30.))
    m = measure(inst, ref, ref, 6)
    assert all(m[f"rec_{k}_status"] == 0 for k in ("hub_queue", "backlog", "network", "service", "delay"))
    assert outstanding(inst, ref, [0], np.array([1e6]), True)[0] == 0


def test_recovery_status_marks_censoring():
    g = np.arange(0, 50, 5.)
    assert settle(np.zeros(10, bool), g, 0) == (0., 0)
    assert settle(np.r_[True, True, np.zeros(8, bool)], g, 0) == (10., 1)
    assert settle(np.ones(10, bool), g, 0)[1] == 2


def test_split_plan_is_feasible_and_never_beats_the_whole_model():
    inst, got = world(), {}

    class Probe(MilpController):
        def __call__(self, t, st):
            got["p"] = self.problem(t, st)
            return {}
    E.simulate(inst, E.draw(inst, 0), E.arrivals_first, Probe(inst, CapacityForecast("oracle", inst, np.full(4, 30.), [120]), [180.], scope=[0, 1, 2, 3]))
    p, kw = got["p"], {"quad": 0., "queue_cost": 22.5}
    full = recovery.solve(**p, gap=1e-4, **kw)
    assert np.isclose(decompose.evaluate(full.slot, p, **kw), full.info["objective"], rtol=1e-6)
    slot, info = decompose.solve(p, most=2, **kw)
    assert info["objective"] >= full.info["bound"] - 1e-6
    for f in slot:
        g = p["nxt"][f]
        assert slot[f] >= p["first"][f]
        assert g not in slot or slot[g] >= slot[f] + p["L_next"][f]


def test_duration_targets_end_after_two_clear_half_hours_and_flag_censoring():
    ratio = np.ones((60, 1), np.float32)
    ratio[10:15] = .5
    ratio[16:18] = .5                                        # one clear half hour inside the same episode
    ratio[50:] = .5
    known = np.ones_like(ratio)
    known[2:] = ratio[:-2]
    r = D.targets({"ratio": ratio, "known": known}, np.ones(60, bool))
    at = {t: (e, k, s) for t, e, k, s in zip(r["t"], r["elapsed"], r["left"], r["seen"])}
    assert at[12] == (1, 6, True) and at[14] == (3, 4, True)
    assert not at[55][2]
