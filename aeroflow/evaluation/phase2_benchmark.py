"""The 222-event benchmark, computed from the paired event values of PACE job 7974867.

report/results/phase2_events.txt holds one row per event and phase2_core.jsonl the averages of every policy. Both were
written on the cluster by scripts/pack_events.py and are checked against the checksums printed there. Everything the
website, README and report say about this benchmark comes from build(). Nothing here changes a plan or a score.

Two kinds of percentage appear, and they answer different questions:
    aggregate: total cost over all events against total cost of the rule. Severe events weigh more.
    event level: the percentage change of each event, then its mean or median. Every event weighs the same."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

import numpy as np

from .economic_impact import BURDEN_H, EVIDENCE, SOURCE, VALUES, break_even, impact, sensitivity

SRC = Path("report/results")
SHA = {"phase2_events.txt": "060fa0021ba164c9f7a3fe53a783d681a09e040c1f5add3dc6841ae38f177e45",
       "phase2_core.jsonl": "d4b6073bafee31b77bdabddb7fd4c84d1d130f0d6de3a8359f7ba9740930be8c"}
JOB = "7974867"
PLANS = [("hybrid", "Unrestricted optimization"), ("hybrid_1pct", "At most 1% cancelled"), ("hybrid_cap0", "Zero cancellations")]
T0 = dt.datetime(2022, 12, 31)      # start of half hour 0, UTC
PRE_H, POST_H = 3, 6                # hours simulated before the loss and after the planning horizon
DRAWS = 3000


def load():
    out = []
    for n, sha in SHA.items():
        raw = (SRC / n).read_bytes()
        if hashlib.sha256(raw).hexdigest() != sha:
            raise ValueError(f"{n} does not match the checksum computed on the cluster")
        out.append(raw.decode())
    rows = [r.split() for r in out[0].split("\n")]
    return [r[0] for r in rows], np.array([[float(v) for v in r[1:]] for r in rows]), [json.loads(x) for x in out[1].split("\n")]


def resamples(ids, draws=DRAWS):
    """Whole days are drawn with replacement, because events on one day share weather and flights."""
    day = np.unique([i[-8:] for i in ids], return_inverse=True)[1]
    rng = np.random.default_rng(0)
    where = [np.nonzero(day == d)[0] for d in range(day.max() + 1)]
    return [np.concatenate([where[d] for d in rng.integers(0, len(where), len(where))]) for _ in range(draws)]


def stat(f, n, picks):
    v = np.array([f(i) for i in picks])
    return {"value": float(f(np.arange(n))), "ci95": [float(x) for x in np.nanquantile(v, [.025, .975])]}


def build(cfg: dict, hubs: list[str]) -> dict:
    """cfg is the run configuration, hubs the airports of the earlier benchmark, busiest first."""
    ids, x, core = load()
    n, picks, base, hours = len(ids), resamples(ids), x[:, 2], x[:, 3]
    code, days = np.array([i[:3] for i in ids]), [i[-8:] for i in ids]
    old = np.isin(code, hubs)
    severe = np.argsort(-base)[:round(.1 * n)]
    start = [T0 + dt.timedelta(minutes=30 * int(b)) for b in x[:, 0]]
    if any((s - dt.timedelta(hours=9)).strftime("%Y%m%d") != d for s, d in zip(start, days, strict=True)):
        raise ValueError("event times and event names disagree")
    meta = next(r for r in core if r[0] == "meta")
    P = {r[1]: r[2:] for r in core if r[0] == "p"}
    if (n, len(set(days)), int((~old).sum()), int(old.sum())) != (meta[2], meta[3], meta[4], meta[7]):
        raise ValueError("event counts disagree with the cluster report")
    plans, vt = {}, VALUES["central"]
    for k, (p, name) in enumerate(PLANS):
        dc, dh, dn, gone = x[:, 4 + 4 * k], -x[:, 5 + 4 * k], x[:, 6 + 4 * k], x[:, 7 + 4 * k]
        net, pct = vt * (dh - BURDEN_H * dn), 100 * dc / base
        args = (hours.mean(), hours.mean() - dh.mean(), 0., dn.mean())

        def ratio(i, dc=dc):
            return 100 * dc[i].sum() / base[i].sum()
        keep = np.ones(n, bool)
        keep[severe] = False
        groups = {}
        for g, m in (("original", old), ("new", ~old)):
            sub = np.nonzero(m)[0]
            s = [i[m[i]] for i in picks]
            groups[g] = {"events": len(sub), "days": len({days[i] for i in sub}), "airports": len(set(code[m])), "cost_pct": {
                "value": float(ratio(sub)), "ci95": [float(z) for z in np.quantile([ratio(i) for i in s], [.025, .975])]},
                "wins": float((dc[sub] < 0).mean()), "net_usd": float(net[sub].mean())}
        plans[p] = {
            "name": name, "cost": P[p][0], "cost_change": stat(lambda i, z=dc: z[i].mean(), n, picks),
            "aggregate_pct": stat(ratio, n, picks), "event_mean_pct": stat(lambda i, z=pct: z[i].mean(), n, picks),
            "event_median_pct": stat(lambda i, z=pct: np.median(z[i]), n, picks), "wins": stat(lambda i, z=dc: (z[i] < 0).mean(), n, picks),
            "ties": int((dc == 0).sum()), "cancelled": float(gone.mean()), "cancelled_pax": float(dn.mean()), "delay_hours_avoided": float(dh.mean()),
            "delay_pct": float(-100 * dh.mean() / hours.mean()), **{k2: v for k2, v in impact(*args).items() if k2.endswith("usd")},
            "net": stat(lambda i, z=net: z[i].mean(), n, picks), "net_median": stat(lambda i, z=net: np.median(z[i]), n, picks),
            "net_positive": float((net > 0).mean()), "break_even_h": break_even(dh.mean(), dn.mean()), "sensitivity": sensitivity(*args),
            "at_published_delays": [e | {"net_usd": impact(*args, burden_h=e["hours"])["net_usd"]} for e in EVIDENCE], "groups": groups,
            "severe_share": float(dc[severe].sum() / dc.sum()), "pct_without_severe": float(ratio(np.nonzero(keep)[0]))}
        if abs(plans[p]["aggregate_pct"]["value"] - P[p][7][3]) > .01 or max(abs(a - b) for a, b in zip(
                plans[p]["cost_change"]["ci95"], P[p][7][1:3], strict=True)) > 2:
            raise ValueError(f"{p}: event rows disagree with the cluster report")
    D = {r[1]: {"diff": r[2], "ci95": r[3:5]} for r in core if r[0] == "d"}
    dur, err = {r[1]: r[2] for r in core if r[0] == "t"}, {r[1]: r[2] for r in core if r[0] == "e"}
    H, s = cfg["replay"]["horizon_h"], cfg["splits"]
    count = {d: days.count(d) for d in days}

    def against(a, b):
        return D[f"{a} minus {b}"] | {"pct": 100 * D[f"{a} minus {b}"]["diff"] / P[b][0]}
    return {
        "job": JOB, "git_revision": meta[1], "records": SHA, "events": n, "days": len(set(days)), "airports": len(set(code)), "replications": meta[5],
        "baseline": {"policy": "af", "cost": P["af"][0], "pax_delay_h": P["af"][1]},
        "timeline": {
            "data": [f"{cfg['data']['start'][0]}-{cfg['data']['start'][1]:02d}", f"{cfg['data']['end'][0]}-{cfg['data']['end'][1]:02d}"],
            "train_end": s["train_end"], "validation_end": s["val_end"], "first_event_utc": min(start).isoformat(), "last_event_utc": max(start).isoformat(),
            "earlier_first_day": meta[8], "earlier_last_day": meta[9], "validation_events": meta[10], "validation_days": meta[11],
            "policies_frozen_utc": meta[12], "planning_h": H, "simulated_h": PRE_H + H + POST_H, "flights_per_event": P["af"][6], "price_year": SOURCE["price_year"]},
        "earlier": {"events": meta[6], "events_also_here": meta[7], "airports": len(hubs)},
        "overlap": {"events_sharing_a_day": sum(count[d] > 1 for d in days), "most_on_one_day": max(count.values())},
        "value_of_time": VALUES | {"unit": SOURCE["unit"]}, "cancellation_burden_h": BURDEN_H, "source": SOURCE, "plans": plans, "chosen": json.loads(next(r[1] for r in core if r[0] == "c")),
        "duration": {"history_mae": dur["history_by_elapsed"], "learned_mae": dur["lgbm_survival"],
                     "error_cut_pct": 100 * (1 - dur["lgbm_survival"] / dur["history_by_elapsed"]),
                     "plan_vs_history_pct": 100 * (P["hybrid_fc_dur_survival"][0] / P["hybrid_fc_dur_history"][0] - 1),
                     "chosen_vs_duration": against("hybrid", "hybrid_fc_dur_survival")},
        "forecast": {"typical_rmse": err["climatology"], "gnn_rmse": err["gnn"], "error_cut_pct": 100 * (1 - err["gnn"] / err["climatology"]),
                     "cost_cut_pct": 100 * (1 - P["hybrid_fc_gnn"][0] / P["hybrid_fc_climatology"][0]), "oracle_vs_chosen": against("hybrid_fc_oracle", "hybrid")},
        "scenarios": against("hybrid_scen_b0", "hybrid_fc_gnn"), "risk_averse": against("hybrid_scen_b1", "hybrid_scen_b0"), "five_airports": against("hybrid_scope", "hybrid"),
        "limited_solver": {p: {"solves": P[p][8][0], "no_plan": P[p][8][3], "draft_over_limit": P[p][8][4]} for p in ("hybrid_1pct", "hybrid_cap0")},
        "decomposition": {"events": next(r[1] for r in core if r[0] == "s"), "limit_s": next(r[2] for r in core if r[0] == "s"), "sizes": [
            dict(zip(("airports", "slots", "flights", "binaries", "full_s", "full_found", "split_s", "split_cost_pct"), r[1:], strict=True)) for r in core if r[0] == "z"]},
        "policies": {p: dict(zip(("cost_min", "pax_delay_h", "pax_cancelled", "cancelled", "circling_min", "unfinished", "flights"), v[:7], strict=True)) for p, v in P.items()}}
