import datetime as dt

import numpy as np
import polars as pl
import pytest

from aeroflow.data import bts, fixture, weather
from aeroflow.features import panel as P
from aeroflow.io import load_config

CFG = load_config("configs/fixture.yaml")
H = 2


@pytest.fixture(scope="module")
def flights():
    return fixture.load(CFG)[0]


@pytest.fixture(scope="module")
def pan(flights):
    end = CFG["splits"]["train_end"]
    return P.build(flights, P.top_airports(flights, 8, dt.datetime.fromisoformat(end)), end)


def row(**k):
    base = {"FlightDate": "2023-07-01", "Reporting_Airline": "ZZ", "Tail_Number": "N1",
                "Flight_Number_Reporting_Airline": "1", "Origin": "ATL", "Dest": "LAX", "CRSDepTime": "2330", "DepDelay": 60.,
                "TaxiOut": 10., "TaxiIn": 5., "ArrDelay": 50., "Cancelled": 0., "CancellationCode": None, "Diverted": 0.,
                "CRSElapsedTime": 300., "ActualElapsedTime": 290., "Distance": 1946.}
    return base | k


def test_cross_midnight_utc_and_duplicates():
    df, q = bts.clean(pl.DataFrame([row(), row()], schema=bts.COLS))
    assert q["duplicates_removed"] == 1 and df.height == 1
    assert df["sched_dep"][0] == dt.datetime(2023, 7, 2, 3, 30)
    assert df["act_arr"][0] == dt.datetime(2023, 7, 2, 9, 20)


def test_daylight_saving_offsets():
    rows = [row(FlightDate="2023-03-11", CRSDepTime="0900"), row(FlightDate="2023-03-13", CRSDepTime="0900"),
            row(FlightDate="2023-03-12", CRSDepTime="0230")]
    df, q = bts.clean(pl.DataFrame(rows, schema=bts.COLS))
    assert [t.hour for t in df["sched_dep"]] == [14, 13]
    assert q["invalid_schedule_time"] == 1


def test_schema_change_is_rejected():
    with pytest.raises(ValueError, match="schema"):
        bts.clean(pl.DataFrame([row()], schema=bts.COLS).drop("DepDelay"))


def test_known_gaps_resolve_and_unknown_airports_are_not_dropped_silently():
    df, _ = bts.clean(pl.DataFrame([row(Origin="PBI")], schema=bts.COLS))
    assert df.height == 1
    with pytest.raises(ValueError, match="unknown airports"):
        bts.clean(pl.DataFrame([row(Origin="Q0Q")], schema=bts.COLS))


def test_backlog_matches_brute_force(flights, pan):
    j, t = 0, 1500
    now = pan.times[t].item()
    f = flights.filter((pl.col("origin") == pan.codes[j]) & ~pl.col("cancelled") & (pl.col("sched_dep") < now)
                       & (pl.col("act_dep") >= now))
    assert pan.backlog[t, j] == f.height


def test_state_ignores_the_future(flights, pan):
    """Changing every outcome at or after t must leave the state at t unchanged."""
    t = 2000
    now = pan.times[t].item()
    late = flights.with_columns(
        dep_delay=pl.when(pl.col("act_dep") >= now).then(pl.col("dep_delay") + 500).otherwise("dep_delay"),
        arr_delay=pl.when(pl.col("act_arr") >= now).then(pl.col("arr_delay") + 500).otherwise("arr_delay"),
        act_dep=pl.when(pl.col("act_dep") >= now).then(pl.col("act_dep") + pl.duration(minutes=500))
        .otherwise("act_dep"),
        act_arr=pl.when(pl.col("act_arr") >= now).then(pl.col("act_arr") + pl.duration(minutes=500))
        .otherwise("act_arr"),
        # A flight that already left early cannot be cancelled afterwards.
        cancelled=pl.when((pl.col("sched_dep") >= now) & ~(pl.col("act_dep") < now).fill_null(False))
        .then(True).otherwise("cancelled"))
    q = P.build(late, pan.codes, CFG["splits"]["train_end"])
    np.testing.assert_allclose(q.state[: t + 1], pan.state[: t + 1], atol=1e-4)


def test_splits_are_chronological_and_purged(pan):
    m = P.split_masks(pan.times, CFG["splits"]["train_end"], CFG["splits"]["val_end"], H)
    assert not (m["train"] & m["val"]).any() and not (m["val"] & m["test"]).any()
    gap = pan.times[m["val"]].min() - pan.times[m["train"]].max()
    assert gap > np.timedelta64((H + 2) * P.BIN, "m")


def test_threshold_uses_training_only(pan):
    m = P.split_masks(pan.times, CFG["splits"]["train_end"], CFG["splits"]["val_end"], H)
    a = P.targets(pan, H, m["train"])["threshold"].copy()
    pan2 = P.Panel(**{**pan.__dict__, "backlog": np.where(m["test"][:, None], 99, pan.backlog)})
    np.testing.assert_array_equal(a, P.targets(pan2, H, m["train"])["threshold"])


def test_weather_parsing_and_rejection_of_web_pages(tmp_path):
    f = tmp_path / "a.csv"
    f.write_text('"STATION","DATE","WND","CIG","VIS","TMP"\n'
                 '"1","2024-07-01T00:52:00","160,1,N,0046,1","22000,5,9,N","016093,5,N,5","+0256,5"\n'
                 '"1","2024-07-01T01:52:00","999,9,9,9999,9","99999,9,9,9","999999,9,9,9","+9999,9"\n')
    d = weather.parse(f)
    assert d.select("wind_ms", "visibility_m", "ceiling_m", "temp_c").row(0) == pytest.approx((4.6, 16093., 22000., 25.6))
    assert d.select("wind_ms", "visibility_m", "ceiling_m", "temp_c").row(1) == (None,) * 4
    f.write_text("<!DOCTYPE html>\n")
    with pytest.raises(ValueError, match="station file"):
        weather.parse(f)
