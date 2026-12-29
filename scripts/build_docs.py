"""Build report/report.pdf and README.md from web/public/data. Every number comes from those files.

Usage: python scripts/build_docs.py
Unfinished results print as "Pending". Nothing is typed in by hand.
"""
from __future__ import annotations

import datetime as dt
import re
import shutil
import statistics
import subprocess
from pathlib import Path

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from aeroflow.io import read_json

D, R = Path("web/public/data"), Path("report")
EDA, NET, RES, CASES, PAR = (read_json(D / f"{n}.json") for n in ("eda", "network", "results", "cases", "pareto"))
ECO = read_json(D / "economic_impact.json") if (D / "economic_impact.json").exists() else None
P2 = read_json(D / "phase2.json")
SC = {k: read_json(D / "scenarios" / f"{k}.json") for k in ("atl", "ord", "dfw", "den")}
POL = {"original_fcfs": "Original schedule", "arrivals_first": "Arrivals first", "greedy_downstream": "Greedy by later legs",
       "ration_by_schedule": "Ration by schedule", "milp_once": "Optimized once", "milp_no_forecast": "Optimized, no forecast",
       "milp_persistence": "Optimized, persistence", "milp_historical": "Optimized, mean duration",
       "milp_stochastic": "Optimized, scenarios", "milp_cvar": "Optimized, CVaR", "milp_oracle": "Perfect information"}
MOD = {"historical": "Historical average", "persistence": "Persistence", "linear": "Linear", "lgbm_temporal": "LightGBM, time",
       "lgbm_weather": "LightGBM, time and weather", "lgbm_graph": "LightGBM, with network", "gnn": "Graph network",
       "gnn_no_edges": "Graph network, no edges"}
HZ = {"1": "30 min", "2": "1 h", "6": "3 h", "12": "6 h"}
C = {"original_fcfs": "#d9541e", "ration_by_schedule": "#257de0", "milp_historical": "#008a78", "no_disruption": "#7a8699"}
LEFT = {"Response", "Period or value", "Event", "Service variability"}
PENDING = "*Pending. This result appears when the held-out evaluation finishes.*"


def n(x, d=0):
    return f"{x:,.{d}f}"


def table(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "|".join(":--" if i == 0 or h in LEFT else "--:" for i, h in enumerate(head)) + "|",
                      *("| " + " | ".join(map(str, r)) + " |" for r in rows)])


def figures():
    plt.rcParams.update({"font.family": "serif", "font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.grid": True, "grid.color": "#e3e6ea", "axes.axisbelow": True, "figure.dpi": 150})
    out = R / "figures"
    out.mkdir(parents=True, exist_ok=True)

    def save(f, name):
        f.tight_layout()
        f.savefig(out / f"{name}.pdf", metadata={"CreationDate": None})
        plt.close(f)

    f, ax = plt.subplots(1, 2, figsize=(6.8, 2.5))
    m = EDA["monthly"]
    x = np.arange(len(m))
    ax[0].plot(x, [100 * v["late15"] for v in m], color="#257de0")
    ax[0].set(ylabel="Arrivals 15+ min late, %", ylim=(0, None), xticks=x[::6], xticklabels=[v["month"] for v in m][::6])
    p = EDA["propagation"]
    ax[1].bar(range(len(p)), [v["mean"] for v in p], color="#257de0", width=.7)
    ax[1].set(ylabel="Next departure delay, min", xlabel="Arrival delay of the same aircraft, min",
              xticks=range(len(p)), xticklabels=["early"] + [f"{v['lo']}-{v['hi']}" for v in p[1:]])
    ax[1].tick_params(axis="x", labelsize=7.5)
    ax[1].grid(axis="x", visible=False)
    save(f, "eda")

    f, ax = plt.subplots(1, 2, figsize=(6.8, 2.6), sharey=True)
    for a, k, t in ((ax[0], "atl", "Atlanta, 60% cut for 4 h"), (ax[1], "den", "Denver, closed for 90 min")):
        s = SC[k]
        x = np.arange(12 * 17) / 12
        for q in ("no_disruption", "original_fcfs", "ration_by_schedule", "milp_historical"):
            a.plot(x, s["policies"][q]["queue5"][:len(x)], color=C[q], lw=1.4, ls="--" if q == "no_disruption" else "-",
                   label={"no_disruption": "No disruption", "milp_historical": "Optimized"}.get(q, POL.get(q)))
        a.axvspan(s["disruption"][0] / 60, s["disruption"][1] / 60, color="#d9541e", alpha=.09, lw=0)
        a.set(title=t, xlabel="Hours into the scenario")
    ax[0].set_ylabel("Aircraft waiting")
    ax[0].legend(frameon=False, fontsize=7.5)
    save(f, "queues")

    f, ax = plt.subplots(figsize=(4.6, 2.7))
    pts = PAR["points"]
    for e, lab in ((True, "Efficient"), (False, "Dominated")):
        q = [v for v in pts if v["efficient"] == e]
        ax.scatter([v["cancelled"] for v in q], [v["excess_delay_min"] / 60 for v in q], s=26, label=lab,
                   facecolor="#008a78" if e else "white", edgecolor="#008a78")
    ax.set(xlabel="Flights cancelled", ylabel="Extra delay, hours")
    ax.legend(frameon=False)
    save(f, "pareto")


def scenario_table():
    rows = []
    for s in SC.values():
        for p in ("original_fcfs", "ration_by_schedule", "milp_historical"):
            v = s["policies"][p]["kpis"]
            rows.append([s["hub"], {"original_fcfs": "Original", "ration_by_schedule": "Ration", "milp_historical": "Optimized"}[p], n(v["excess_delay_min"] / 60),
                         n(v["cancelled"]), n(v["airborne_wait_min"] / 60), n(v["peak_queue"]),
                         n(v["recovery_min"] / 60, 1), n(v["cost_min"] / 1000, 1)])
    return table(["Hub", "Response", "Extra delay, h", "Cancelled, flights", "Circling, h", "Peak queue, aircraft", "Recovery, h",
                  "Cost, k min"], rows)


def forecast_table(target, metric, d):
    f = RES["forecast"]
    if not f:
        return PENDING
    names = [m for m in MOD if m in f["1"][target]["scores"]]
    best = {h: min(f[h][target]["scores"][m][metric] for m in names) for h in HZ}

    def cell(m, h):
        v = f[h][target]["scores"][m][metric]
        return f"**{n(v, d)}**" if v == best[h] else n(v, d)
    return table(["Model", *HZ.values()], [[MOD[m], *(cell(m, h) for h in HZ)] for m in names])


def paired_table(target, d):
    f = RES["forecast"]
    if not f:
        return PENDING
    rows = []
    for k in f["1"][target]["paired"]:
        a, b = k.split(" minus ")
        rows.append([f"{MOD[a]} vs {MOD[b]}", *(
            f"{f[h][target]['paired'][k]['diff']:+.{d}f} [{f[h][target]['paired'][k]['ci95'][0]:+.{d}f}, "
            f"{f[h][target]['paired'][k]['ci95'][1]:+.{d}f}]" for h in HZ)])
    return table(["Comparison", *HZ.values()], rows)


def gap_text():
    """Solver gaps of the stored Disruption Lab plans: the solver's own figure and the gap in plan cost."""
    s = [z for x in SC.values() for z in x["policies"]["milp_historical"]["solves"] if z["incumbent"]]
    known = sorted((z for z in s if z["gap"] is not None), key=lambda z: z["gap"])
    if len(known) < len(s) or any(z["solver_gap"] is None or z["solver_gap"] > .01 for z in s):
        raise SystemExit("a stored solve lacks a gap or missed its tolerance: rewrite the report text")
    top, g = known[-1], [z["gap"] for z in known]
    return {"gap_n": len(s), "gap_raw": n(100 * max(z["solver_gap"] for z in s), 2), "gap_med": n(100 * statistics.median(g), 1),
            "gap_min": n(100 * g[0], 1), "gap_max": n(100 * g[-1], 1), "gap_abs": n(top["objective"] - top["bound"])}


def interval_text():
    f = RES["forecast"]
    if not f:
        return PENDING
    return "Coverage of the 90% intervals on the test period: " + ", ".join(
        f"{n(100 * f[h]['interval90']['coverage'], 1)}% at {HZ[h]}" for h in HZ) + "."


def recovery_table():
    r = RES["recovery"]
    if not r:
        return PENDING
    P = r["policies"]
    return table(["Policy", "Cost change, min", "95% interval, min", "Cancelled, flights", "Recovery, h", "Solve, s"], [
        [POL[k], n(P[k]["cost_min"]["vs_original"]), f"[{n(P[k]['cost_min']['ci95'][0])}, {n(P[k]['cost_min']['ci95'][1])}]",
         n(P[k]["cancelled"]["mean"]), n(P[k]["recovery_min"]["mean"] / 60, 1),
         n(P[k]["solver"]["median_s"], 2) if "solver" in P[k] else "none"]
        for k in sorted(P, key=lambda k: P[k]["cost_min"]["mean"])])


RP = {"original_fcfs": "Original schedule", "arrivals_first": "Arrivals first", "opt_fcfs_climatology": "Typical recovery, no landing rule",
      "opt_unweighted_gnn": "Graph network, flights equal", "opt_none": "No forecast", "opt_persistence": "Persistence",
      "opt_climatology": "Typical recovery", "opt_lgbm_local": "LightGBM, own airport", "opt_lgbm_graph": "LightGBM, with network",
      "opt_gnn_no_edges": "Graph network, no edges", "opt_gnn": "Graph network", "opt_gnn_scenarios": "Graph network, scenarios",
      "opt_oracle": "Perfect information"}


def replay_table():
    P = RES["replay"]["policies"]
    return table(["Policy", "Cost, k min", "Change, k min", "95% interval", "Cancelled", "Passenger delay, k h", "Passengers cancelled"], [
        [RP[k], n(v["cost_min"]["mean"] / 1000, 1), n(v["cost_min"]["vs_original"] / 1000, 1),
         f"[{n(v['cost_min']['ci95'][0] / 1000, 1)}, {n(v['cost_min']['ci95'][1] / 1000, 1)}]", n(v["cancelled"]["mean"]),
         n(v["pax_delay_h"]["mean"] / 1000), n(v["pax_cancelled"]["mean"])]
        for k, v in sorted(P.items(), key=lambda x: x[1]["cost_min"]["mean"])])


def replay_table_usd():
    """README version: one row per plan, with the passenger time cost in dollars."""
    P, S = RES["replay"]["policies"], ECO["strategies"]
    return table(["Plan", "Combined cost, thousand delay min", "Change", "Flights cancelled", "Passenger delay, thousand h", "Passengers cancelled",
                  "Passenger time cost, million USD", "Change, million USD"], [
        [f"**{RP[k]}**" if k == "opt_gnn" else RP[k], n(v["cost_min"]["mean"] / 1000, 1),
         "baseline" if k == "original_fcfs" else f"{100 * v['cost_min']['vs_original'] / P['original_fcfs']['cost_min']['mean']:.1f}%",
         n(v["cancelled"]["mean"]), n(v["pax_delay_h"]["mean"] / 1000), n(v["pax_cancelled"]["mean"]), n(S[k]["cost_usd"] / 1e6, 2),
         "baseline" if k == "original_fcfs" else f"{S[k]['vs_original_usd'] / 1e6:+.2f}"]
        for k, v in sorted(P.items(), key=lambda x: x[1]["cost_min"]["mean"])])


def accuracy_table():
    R = RES["replay"]
    o = R["policies"]["opt_oracle"]["cost_min"]["mean"]
    return table(["Forecast", "Error (RMSE)", "Cost above perfect information, min"], [
        [RP[f"opt_{k}"], n(v["rmse"], 4), n(R["policies"][f"opt_{k}"]["cost_min"]["mean"] - o)]
        for k, v in sorted(R["accuracy"].items(), key=lambda x: x[1]["rmse"])])


def replay_context():
    R, L = RES["replay"], RES["loads"]
    P, D = R["policies"], R["paired"]

    def pair(a, b, k="cost_min"):
        x = D[f"{a} minus {b}"][k]
        return f"{n(x['diff'])} minutes [{n(x['ci95'][0])}, {n(x['ci95'][1])}]"
    g, a, c = P["opt_gnn"], P["arrivals_first"], P["opt_climatology"]
    dd = D["opt_gnn minus arrivals_first"]["cost_min"]
    return {
        "rp_n": R["episodes"], "rp_days": R["days"], "rp_reps": R["replications"], "rp_val": RES["replay_val"]["episodes"],
        "rp_table": replay_table(), "rp_acc": accuracy_table(), "rp_pct": n(100 * (1 - g["cost_min"]["mean"] / a["cost_min"]["mean"])),
        "rp_lo": n(-100 * dd["ci95"][1] / a["cost_min"]["mean"]), "rp_hi": n(-100 * dd["ci95"][0] / a["cost_min"]["mean"]),
        "rp_opct": n(100 * (1 - g["cost_min"]["mean"] / P["original_fcfs"]["cost_min"]["mean"])),
        "rp_canc": n(g["cancelled"]["mean"]), "rp_pcanc": n(g["pax_cancelled"]["mean"], 0), "rp_pdel": n(100 * (1 - g["pax_delay_h"]["mean"] / a["pax_delay_h"]["mean"])),
        "rp_win": n(100 * R["wins_vs_arrivals_first"]["opt_gnn"]), "rp_af": pair("opt_gnn", "arrivals_first"),
        "rp_rule": pair("opt_climatology", "opt_fcfs_climatology"), "rp_clim": pair("opt_gnn", "opt_climatology"),
        "rp_none": pair("opt_gnn", "opt_none"), "rp_edges": pair("opt_gnn", "opt_gnn_no_edges"), "rp_scen": pair("opt_gnn_scenarios", "opt_gnn"),
        "rp_voi": n(-D["opt_oracle minus opt_gnn"]["cost_min"]["diff"]), "rp_w": pair("opt_gnn", "opt_unweighted_gnn"),
        "rp_wpax": n(-D["opt_gnn minus opt_unweighted_gnn"]["pax_cancelled"]["diff"]),
        "rp_rmse": n(100 * (1 - R["accuracy"]["gnn"]["rmse"] / R["accuracy"]["climatology"]["rmse"])),
        "rp_cpct": n(100 * (1 - g["cost_min"]["mean"] / c["cost_min"]["mean"])), "pax_mean": n(L["mean_pax"]),
        "cargo_med": n(L["median_cargo_lb"]), "load_match": n(100 * L["matched_by_carrier_route_month"], 2),
        "rp_slow": n(max(v["solver"]["max_s"] for v in P.values() if "solver" in v)),
        "rp_mids": n(max(v["solver"]["median_s"] for v in P.values() if "solver" in v), 1)}


def usd(x, d=2):
    return f"{'-' if x < 0 else ''}\\${abs(x) / 1e6:,.{d}f} million"


def economic_context():
    c, s, v = ECO["comparisons"][0], ECO["source"], ECO["value_of_time"]
    m = [e["net_usd"] for e in c["at_published_delays"]]
    return {
        "ec_net": usd(c["net_usd"]), "ec_kind": "benefit" if c["net_usd"] >= 0 else "loss", "ec_gross": usd(c["gross_usd"]), "ec_burden": usd(c["cancellation_usd"]),
        "ec_dh": n(c["delay_hours_avoided"]), "ec_dn": n(c["extra_cancelled_movements"]), "ec_t": n(ECO["cancellation_burden_h"]),
        "ec_v": f"\\${v['central']:.2f}", "ec_lo": f"\\${v['low']:.2f}", "ec_hi": f"\\${v['high']:.2f}", "ec_year": ECO["price_year"],
        "ec_even": n(c["break_even_h"], 1) if c["break_even_h"] else "no threshold", "ec_url": s["url"],
        "rp_usd": replay_table_usd(), "ec_rule": usd(abs(ECO["strategies"]["arrivals_first"]["vs_original_usd"])), "ec_hb": n(c["passenger_delay_h"]["baseline"]), "ec_ho": n(c["passenger_delay_h"]["optimized"]),
        "ec_nb": n(c["cancelled_movements"]["baseline"]), "ec_no": n(c["cancelled_movements"]["optimized"]),
        "ec_h07": c["at_published_delays"][0]["hours"], "ec_h08": n(c["at_published_delays"][1]["hours"], 1), "ec_hd": c["at_published_delays"][2]["hours"],
        "ec_n07": usd(m[0]), "ec_n08": usd(m[1]), "ec_nd": usd(m[2]),
        "ec_sens": table(["Assumed hours per cancelled passenger", f"Lower value, \\${v['low']:.2f}", f"Central value, \\${v['central']:.2f}", f"Upper value, \\${v['high']:.2f}"],
                         [[r["burden_h"], *(n(r[f"{k}_usd"] / 1e6, 2) for k in ("low", "central", "high"))] for r in c["sensitivity"]]),
        "ec_comp": table(["Plan against baseline", "Delay avoided, h", "Extra cancelled", "Gross", "Cancellation", "Net", "Break-even, h"], [
            [f"{RP[x['optimized']]} vs {RP[x['baseline']].lower()}", n(x["delay_hours_avoided"]), n(x["extra_cancelled_movements"]),
             *(n(x[k] / 1e6, 2) for k in ("gross_usd", "cancellation_usd", "net_usd")), n(x["break_even_h"], 1) if x["break_even_h"] else "none"]
            for x in ECO["comparisons"]])}


def month(iso, back=0):
    return f"{dt.date.fromisoformat(iso[:10]) - dt.timedelta(days=back):%B %Y}"


def benchmark_context():
    """The 222-event benchmark. Plans: u unrestricted, o at most 1 percent, z zero cancellations."""
    b, t = P2, P2["timeline"]
    plans = b["plans"]
    y, H = t["price_year"], b["cancellation_burden_h"]

    def ci(x, d=1, k=1.):
        return f"{n(k * x['ci95'][0], d)} to {n(k * x['ci95'][1], d)}"

    def cut(x, d=1):
        lo, hi = sorted(-v for v in x["ci95"])
        return f"{n(lo, d)}% to {n(hi, d)}%"
    c = {"b_n": b["events"], "b_days": b["days"], "b_air": b["airports"], "b_reps": b["replications"], "b_job": b["job"], "b_year": y, "b_t": n(H),
         "b_from": month(t["first_event_utc"]), "b_to": month(t["last_event_utc"]), "b_data0": month(t["data"][0] + "-01"), "b_data1": month(t["data"][1] + "-01"),
         "b_train1": month(t["train_end"], 1), "b_val0": month(t["train_end"]), "b_val1": month(t["validation_end"], 1), "b_valn": t["validation_events"], "b_vald": t["validation_days"],
         "b_sim": t["simulated_h"], "b_plan": t["planning_h"], "b_fl": n(t["flights_per_event"]), "b_share": b["overlap"]["events_sharing_a_day"], "b_max": b["overlap"]["most_on_one_day"],
         "b_old": b["earlier"]["events_also_here"], "b_oldair": b["earlier"]["airports"]}
    for k, p in (("u", "hybrid"), ("o", "hybrid_1pct"), ("z", "hybrid_cap0")):
        x = plans[p]
        c |= {f"{k}_pct": n(-x["aggregate_pct"]["value"], 1), f"{k}_ci": cut(x["aggregate_pct"]), f"{k}_mean": n(-x["event_mean_pct"]["value"], 1), f"{k}_meanci": cut(x["event_mean_pct"]),
              f"{k}_med": n(-x["event_median_pct"]["value"], 1), f"{k}_medci": cut(x["event_median_pct"]), f"{k}_win": n(100 * x["wins"]["value"]), f"{k}_winci": ci(x["wins"], 0, 100),
              f"{k}_canc": n(x["cancelled"]), f"{k}_pax": n(x["cancelled_pax"]), f"{k}_net": usd(x["net_usd"]), f"{k}_gross": usd(x["gross_usd"]), f"{k}_burden": usd(x["cancellation_usd"]),
              f"{k}_netci": f"{usd(x['net']['ci95'][0])} to {usd(x['net']['ci95'][1])}", f"{k}_netmed": usd(x["net_median"]["value"]), f"{k}_dh": n(x["delay_hours_avoided"]),
              f"{k}_even": n(x["break_even_h"], 1) if x["break_even_h"] else "none", f"{k}_sev": n(100 * x["severe_share"]), f"{k}_rest": n(-x["pct_without_severe"], 1),
              f"{k}_old": n(-x["groups"]["original"]["cost_pct"]["value"], 1), f"{k}_oldci": cut(x["groups"]["original"]["cost_pct"]), f"{k}_new": n(-x["groups"]["new"]["cost_pct"]["value"], 1),
              f"{k}_newci": cut(x["groups"]["new"]["cost_pct"]), f"{k}_newwin": n(100 * x["groups"]["new"]["wins"]), f"{k}_newn": x["groups"]["new"]["events"], f"{k}_newair": x["groups"]["new"]["airports"],
              f"{k}_n07": usd(x["at_published_delays"][0]["net_usd"]), f"{k}_n08": usd(x["at_published_delays"][1]["net_usd"]), f"{k}_nd": usd(x["at_published_delays"][2]["net_usd"])}
    z = plans["hybrid_cap0"]
    c["z_clear"] = "Both intervals exclude zero, so the gain is statistically distinguishable from none" if z["net"]["ci95"][0] > 0 > z["aggregate_pct"]["ci95"][1] else "The intervals do not exclude zero, so the gain is not established"
    names = {"hybrid": "Unrestricted", "hybrid_1pct": "At most 1% cancelled", "hybrid_cap0": "Zero cancellations"}
    c["b_table"] = table(["Strategy", "Cost change, %", "Flights cancelled", "Events won, %", f"Passenger time benefit, million {y} USD"], [
        [names[p], f"{n(x['aggregate_pct']['value'], 1)} [{ci(x['aggregate_pct'])}]", n(x["cancelled"]), n(100 * x["wins"]["value"]), f"{n(x['net_usd'] / 1e6, 2)} [{ci(x['net'], 2, 1e-6)}]"] for p, x in plans.items()])
    c["b_views"] = table(["Strategy", "Aggregate cost, %", "Mean of events, %", "Median event, %", "Earlier airports, %", "New airports, %"], [
        [names[p], *(f"{n(v['value'], 1)} [{ci(v)}]" for v in (x["aggregate_pct"], x["event_mean_pct"], x["event_median_pct"], x["groups"]["original"]["cost_pct"], x["groups"]["new"]["cost_pct"]))] for p, x in plans.items()])
    v, u = b["value_of_time"], plans["hybrid"]
    c["b_sens"] = table(["Assumed hours per cancelled passenger", f"Lower value, \\${v['low']:.2f}", f"Central value, \\${v['central']:.2f}", f"Upper value, \\${v['high']:.2f}"],
                        [[r["burden_h"], *(n(r[f"{k}_usd"] / 1e6, 2) for k in ("low", "central", "high"))] for r in u["sensitivity"]])
    c["b_time"] = table(["Item", "Period or value"], [["Historical flight data", f"{c['b_data0']} to {c['b_data1']}"], ["Model training", f"{c['b_data0']} to {c['b_train1']}"],
                        ["Validation", f"{c['b_val0']} to {c['b_val1']}, {c['b_valn']} events on {c['b_vald']} days"], ["Held-out evaluation", f"{c['b_from']} to {c['b_to']}, {c['b_n']} events on {c['b_days']} days"],
                        ["Airports evaluated", f"{c['b_air']}: {c['b_oldair']} from the earlier benchmark, {c['u_newair']} new"], ["Simulated per event", f"{c['b_sim']} hours of national flights (about {c['b_fl']})"],
                        ["Planning horizon", f"{c['b_plan']} hours"], ["Dollar price year", y]])
    d, f, s, five, z5, lim = b["duration"], b["forecast"], b["scenarios"], b["five_airports"], b["decomposition"], b["limited_solver"]["hybrid_cap0"]
    big = [r for r in z5["sizes"] if r["airports"] >= 20 and r["slots"] == 48]
    q = [r["split_cost_pct"] for r in z5["sizes"]]
    c |= {"d_err": n(d["error_cut_pct"]), "d_l": n(d["learned_mae"]), "d_h": n(d["history_mae"]), "d_plan": n(-d["plan_vs_history_pct"], 1), "d_worse": n(-d["chosen_vs_duration"]["pct"], 1),
          "f_err": n(f["error_cut_pct"]), "f_cost": n(f["cost_cut_pct"]), "f_or": n(-f["oracle_vs_chosen"]["pct"], 1), "s_pct": n(-s["pct"], 1), "s_diff": f"{n(s['diff'])} minutes [{n(s['ci95'][0])}, {n(s['ci95'][1])}]",
          "ra_diff": f"{n(b['risk_averse']['diff'])} minutes [{n(b['risk_averse']['ci95'][0])}, {n(b['risk_averse']['ci95'][1])}]", "v_pct": n(five["pct"], 1),
          "v_diff": f"{n(five['diff'])} minutes [{n(five['ci95'][0])}, {n(five['ci95'][1])}]", "l_none": n(100 * lim["no_plan"] / lim["solves"], 1), "l_over": n(100 * lim["draft_over_limit"] / lim["solves"]),
          "h5_n": z5["events"], "h5_lim": z5["limit_s"], "h5_found": n(100 * big[0]["full_found"]), "h5_20": f"{n(big[0]['split_s'])} against {n(big[0]['full_s'])}", "h5_50": f"{n(big[1]['split_s'])} against {n(big[1]['full_s'])}", "h5_best": n(-min(q)), "h5_worst": n(max(q))}
    return c


def context():
    q, a, d = EDA["quality"], SC["atl"], SC["den"]
    ka, kd = a["policies"], d["policies"]
    z = [abs(x["z"]) for x in RES["queue_check"]]
    sol = [s for s in ka["milp_historical"]["solves"] if s["incumbent"]]
    r = RES["recovery"]
    wins = [k for k, s in SC.items() if s["policies"]["milp_historical"]["kpis"]["cost_min"]
            == min(s["policies"][p]["kpis"]["cost_min"] for p in ("original_fcfs", "ration_by_schedule", "milp_historical"))]
    ctx = {
        "rows": n(q["rows_clean"]), "rows_m": n(q["rows_clean"] / 1e6, 1), "raw": n(q["rows_raw"]), "airports": q["airports"],
        "dropped": q["rows_raw"] - q["rows_clean"], "cancelled": n(q["cancelled"]), "cancel_pct": n(100 * EDA["cancel_rate"], 2),
        "late15": n(100 * EDA["late15_rate"], 1), "median": n(-EDA["quantiles"]["0.5"]), "p99": n(EDA["quantiles"]["0.99"]),
        "mean_delay": n(EDA["mean"], 1), "recover": n(EDA["en_route_recovery_min"], 1), "edges": n(NET["edges"]),
        "eff": n(NET["efficiency"], 3), "ncom": len(NET["communities"]),
        "turns_m": n(sum(v["n"] for v in EDA["propagation"]) / 1e6, 1), "prop60": n(EDA["propagation"][4]["mean"]),
        "top_traffic": ", ".join(NET["ranking"]["traffic"][:5]), "top_between": ", ".join(NET["ranking"]["betweenness"][:5]),
        "zmax": n(max(z), 1), "atl_n": n(a["network_flights"]), "atl_cap": n(a["nominal"]), "atl_low": n(a["nominal"] * a["factor"]),
        "atl_x0": n(ka["original_fcfs"]["kpis"]["excess_delay_min"] / 60), "atl_x1": n(ka["milp_historical"]["kpis"]["excess_delay_min"] / 60),
        "atl_c": n(ka["milp_historical"]["kpis"]["cancelled"]), "atl_q0": n(ka["original_fcfs"]["kpis"]["peak_queue"]),
        "atl_q1": n(ka["milp_historical"]["kpis"]["peak_queue"]), "den_c": n(kd["milp_historical"]["kpis"]["cancelled"]),
        "den_o": n(kd["original_fcfs"]["kpis"]["cost_min"]), "den_m": n(kd["milp_historical"]["kpis"]["cost_min"]),
        "wins": len(wins), "bin": n(max(s["binaries"] for s in sol)), "con": n(max(s["constraints"] for s in sol)),
        "secs": n(max(s["seconds"] for s in sol), 1), **gap_text(),
        "scenario_table": scenario_table(), "mae_table": forecast_table("delay", "mae", 2),
        "brier_table": forecast_table("congested", "brier", 4), "paired_delay": paired_table("delay", 2),
        "paired_cong": paired_table("congested", 4), "interval": interval_text(), "recovery_table": recovery_table(),
        "queue_table": table(["Utilization", "Service variability", "Theory, min", "Simulated, min", "Standard errors apart"], [
            [f"{x['rho']:.0%}", "exponential" if x["scv"] == 1 else "low", n(x["theory_min"], 2), n(x["simulated_min"], 2),
             n(abs(x["z"]), 1)] for x in RES["queue_check"]]),
        "cases_table": table(["Day", "Event", "Flights", "Cancelled", "Share", "Mean delay, min"], [
            [CASES[k]["day"], t, n(CASES[k]["day_flights"]), n(CASES[k]["day_cancelled"]),
             f"{CASES[k]['day_cancelled'] / CASES[k]['day_flights']:.1%}", n(CASES[k]["day_mean_delay"])]
            for k, t in (("notam", "FAA safety notice outage"), ("gerri", "Midwest winter storm"), ("crowdstrike", "CrowdStrike outage"))]),
        "status": "All results below come from finished runs." if r and RES["forecast"] else
                  "**This is a working draft.** The held-out evaluation is still running, so forecasting scores and the eleven-policy "
                  "comparison are marked as pending. The data, network, queueing and single-scenario results are final for this version."}
    if r and RES["forecast"]:
        P, f = r["policies"], RES["forecast"]
        o, a1, orc = P["milp_historical"], P["arrivals_first"], P["milp_oracle"]

        def base(p):          # cost change when circling is charged like any other minute
            return p["delay_min"]["vs_original"] + 240 * p["cancelled"]["vs_original"]
        even = 1 + (base(a1) - base(o)) / (o["airborne_wait_min"]["vs_original"] - a1["airborne_wait_min"]["vs_original"])
        g = {h: f[h]["delay"]["paired"]["gnn minus gnn_no_edges"] for h in HZ}
        d = {h: f[h]["delay"]["scores"] for h in HZ}
        ctx |= {
            "o_delay": n(P["original_fcfs"]["excess_delay_min"]["mean"] / 60), "m_delay": n(o["excess_delay_min"]["mean"] / 60),
            "m_cut": n(-100 * o["excess_delay_min"]["vs_original"] / P["original_fcfs"]["excess_delay_min"]["mean"]),
            "m_canc": n(o["cancelled"]["mean"]), "m_cost": n(-o["cost_min"]["vs_original"]),
            "m_pct": n(-100 * o["cost_min"]["vs_original"] / P["original_fcfs"]["cost_min"]["mean"], 1),
            "a_cost": n(-a1["cost_min"]["vs_original"]),
            "a_pct": n(-100 * a1["cost_min"]["vs_original"] / P["original_fcfs"]["cost_min"]["mean"], 1),
            "a_delay": n(a1["delay_min"]["vs_original"] / 60), "even": n(even, 1),
            "voi": n(o["cost_min"]["mean"] - orc["cost_min"]["mean"]), "s_cost": n(-P["milp_stochastic"]["cost_min"]["vs_original"]),
            "c_cost": n(-P["milp_cvar"]["cost_min"]["vs_original"]), "c_canc": n(P["milp_cvar"]["cancelled"]["mean"]),
            "nf_cost": n(-P["milp_no_forecast"]["cost_min"]["vs_original"]),
            "p95a": n(-o["p95_wait"]["vs_original"], 1), "p95lo": n(-o["p95_wait"]["ci95"][1], 1),
            "p95hi": n(-o["p95_wait"]["ci95"][0], 1), "p95o": n(P["original_fcfs"]["p95_wait"]["mean"], 1),
            "gnn1": n(d["2"]["gnn"]["mae"], 2), "hist1": n(d["2"]["historical"]["mae"], 2),
            "edge_lo": n(-g["1"]["diff"], 2), "edge_hi": n(-g["6"]["diff"], 2),
            "edge_pct": n(-100 * g["6"]["diff"] / d["6"]["gnn_no_edges"]["mae"], 1), "eps": r["episodes"],
            "reps": r["shared_replications"]}
    if RES.get("replay"):
        ctx |= replay_context()
    if ECO:
        ctx |= economic_context()
    extra = benchmark_context()
    if set(extra) & set(ctx):
        raise ValueError(f"duplicate names: {set(extra) & set(ctx)}")
    ctx |= extra
    return ctx


def fill(text, ctx):
    def sub(m):
        if m[1] not in ctx:
            raise KeyError(m[1])
        return str(ctx[m[1]])
    out = re.sub(r"\{\{(\w+)\}\}", sub, text)
    if chr(0x2014) in out:
        raise ValueError("em dash found")
    return out


def main():
    ctx = context()
    figures()
    (R / "report.md").write_text(fill((R / "report.template.md").read_text(), ctx))
    subprocess.run(["pandoc", "report.md", "-o", "report.pdf", "--pdf-engine=pdflatex", "-H", "preamble.tex", "--number-sections"],
                   cwd=R, check=True)
    shutil.copy(R / "report.pdf", "web/public/report.pdf")
    Path("README.md").write_text(fill(Path("docs/README.template.md").read_text(), ctx))
    print("built report and README; pending results:", not (RES["forecast"] and RES["recovery"]))


if __name__ == "__main__":
    main()
