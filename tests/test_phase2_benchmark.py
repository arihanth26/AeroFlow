import json
from pathlib import Path

import numpy as np
import pytest

from aeroflow.evaluation import phase2_benchmark as B

D = Path("web/public/data")
X = json.loads((D / "phase2.json").read_text())


@pytest.fixture(scope="module")
def built():
    cfg = json.loads((D / "results.json").read_text())["config"]
    return B.build(cfg, json.loads((D / "network.json").read_text())["codes"][:cfg["replay"]["hubs"]])


def test_published_file_is_rebuilt_from_the_checked_rows(built):
    assert json.loads(json.dumps(built)) == X


def test_changed_rows_are_refused(monkeypatch):
    monkeypatch.setitem(B.SHA, "phase2_events.txt", "0" * 64)
    with pytest.raises(ValueError, match="checksum"):
        B.load()


def test_event_counts_and_periods():
    ids, *_ = B.load()
    assert len(ids) == len(set(ids)) == X["events"] == 222
    g = X["plans"]["hybrid"]["groups"]
    assert g["original"]["events"] + g["new"]["events"] == 222 and g["original"]["airports"] + g["new"]["airports"] == X["airports"]
    t = X["timeline"]
    assert t["train_end"] < t["validation_end"] <= t["first_event_utc"] < t["last_event_utc"] and t["last_event_utc"][:7] <= t["data"][1]


def test_zero_cancellation_plan_cancels_nothing():
    _, x, _ = B.load()
    assert (x[:, 14:16] == 0).all() and X["plans"]["hybrid_cap0"]["cancellation_usd"] == 0
    assert len({round(r["central_usd"]) for r in X["plans"]["hybrid_cap0"]["sensitivity"]}) == 1


def test_aggregate_mean_and_median_are_different_statistics():
    _, x, _ = B.load()
    p, r = X["plans"]["hybrid"], x[:, 4] / x[:, 2]
    assert p["aggregate_pct"]["value"] == pytest.approx(100 * x[:, 4].sum() / x[:, 2].sum())
    assert p["event_mean_pct"]["value"] == pytest.approx(100 * r.mean()) and p["event_median_pct"]["value"] == pytest.approx(100 * np.median(r))


def test_resampling_keeps_days_whole():
    ids = ["AAA20240101", "BBB20240101", "CCC20240102"]
    for i in B.resamples(ids, 50):
        assert (i == 0).sum() == (i == 1).sum()


def test_zero_cancellation_gain_excludes_zero():
    p = X["plans"]["hybrid_cap0"]
    assert p["net"]["ci95"][0] > 0 and p["aggregate_pct"]["ci95"][1] < 0


def test_no_total_across_events_is_published():
    assert X["overlap"]["events_sharing_a_day"] > 0
    total = X["plans"]["hybrid_cap0"]["net_usd"] * X["events"] / 1e6
    for f in ("README.md", "report/report.md"):
        assert f"{total:,.0f} million" not in Path(f).read_text() and f"{total:,.1f} million" not in Path(f).read_text()
