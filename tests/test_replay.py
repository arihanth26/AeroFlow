import numpy as np
import polars as pl
import pytest

from aeroflow.data import t100
from aeroflow.features.panel import Panel
from aeroflow.forecasting import capacity as K
from aeroflow.optimization.policies import RatioForecast


def toy(T=400, N=3, seed=0):
    r = np.random.default_rng(seed)
    z = np.zeros((T, N), np.float32)
    return Panel(list("ABC"), np.datetime64("2024-01-01", "m") + np.arange(T) * np.timedelta64(30, "m"), z[..., None], ["x"], z, z,
                 r.poisson(8, (T, N)).astype(np.float32), z, z, r.poisson(20, (T, N)).astype(np.float32), np.ones((N, N)))


def test_known_capacity_uses_only_the_past():
    p, tr = toy(), np.arange(400) < 200
    a = K.implied(p, np.full(3, 50.), tr)
    t = 300
    p.moves[t:] = 0
    p.backlog[t + 1:] = 99
    b = K.implied(p, np.full(3, 50.), tr)
    np.testing.assert_array_equal(a["known"][: t + 1], b["known"][: t + 1])
    np.testing.assert_array_equal(a["active"][: t + 1], b["active"][: t + 1])


def test_capacity_is_nominal_without_a_queue():
    p = toy()
    p.backlog[:] = 0
    assert (K.implied(p, np.full(3, 50.), np.ones(400, bool))["ratio"] == 1).all()


def test_target_windows_stay_inside_their_split():
    p = toy(3000)
    s = K.splits(p.times, "2024-02-01", "2024-02-20")
    end = p.times + np.timedelta64(K.LEADS * 30, "m")
    assert (end[s["train"]] < np.datetime64("2024-02-01")).all() and (end[s["allval"]] < np.datetime64("2024-02-20")).all()
    assert not (s["stop"] & s["val"]).any() and not (s["allval"] & s["test"]).any()


def test_ratio_forecast_scales_the_hub_only(busy):
    inst, nom = busy
    pred = np.full((60, K.LEADS), .5)
    cap, prob = RatioForecast(inst, nom, pred)(180., 48)
    assert cap.shape == (1, 6, 48) and prob.sum() == 1
    assert cap[0, 0, :32] == pytest.approx(nom[0] * .5) and cap[0, 0, 32:] == pytest.approx(nom[0])
    assert cap[0, 1] == pytest.approx(nom[1])
    many, prob = RatioForecast(inst, nom, pred, np.array([[-.9] * 16, [.9] * 16]))(180., 48)
    assert many[0, 0, 0] == pytest.approx(nom[0] * .1) and many[1, 0, 0] == pytest.approx(nom[0])


def test_loads_fall_back_in_order():
    t = pl.DataFrame({"carrier": ["AA", "BB"], "origin": ["X", "X"], "dest": ["Y", "Y"], "year": [2024] * 2, "month": [6] * 2,
                      "deps": [10., 30.], "seats": [0., 0.], "pax": [1000., 1500.], "freight": [100., 0.]},
                     schema_overrides={"year": pl.Int32, "month": pl.Int32})
    f = pl.DataFrame({"carrier": ["AA", "CC", "CC"], "origin": ["X", "X", "Q"], "dest": ["Y"] * 3,
                      "sched_dep": [np.datetime64("2024-06-05T10:00", "us")] * 3})
    a = t100.attach(f, t)
    assert a["est_pax"].to_list() == [100., 62.5, 62.5]
    assert a["load_source"].to_list() == ["carrier route month", "route month", "overall mean"]
