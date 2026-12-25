"""Value passenger time in finished replays, in US dollars.

This runs after the experiments. It never changes a plan, a score or the optimizer's objective.

    gross        = V * (H_base - H_opt)       delay hours avoided on flights that operated
    cancellation = V * T * (N_opt - N_base)   burden of the extra cancelled passenger movements
    net          = gross - cancellation

H is pax_delay_h: estimated passengers times hours late, summed over flights that operated. A cancelled flight adds zero
to H, so its passengers are charged once, through T, which stands for their whole delay against the original schedule.
N is pax_cancelled: estimated passenger movements. One person on two cancelled legs counts twice.
cost_min is not used, because it already mixes lateness, circling and a cancellation price.

Positive values are benefits. Negative values are losses and are never clamped.
"""
from __future__ import annotations

import math

VERSION = "1.1"
VALUES = {"low": 49.73, "central": 60.22, "high": 74.53}      # USD per passenger-hour, from SOURCE
BURDEN_H = 4.0                                                # ASSUMED, equal to the optimizer's 240 delay minutes
BURDENS_H = (2, 4, 6, 8, 10, 12)
SOURCE = {
    "title": "FAA Airport Benefit-Cost Analysis Guidance", "publisher": "Federal Aviation Administration", "year": 2026,
    "url": "https://www.faa.gov/regulations_policies/policy_guidance/benefit_cost/FAA-Airport-Benefit-Cost-Guidance.pdf",
    "table": "Appendix F, Table F-2, intercity air and high-speed rail, all purposes", "price_year": 2023,
    "unit": "USD per passenger-hour", "personal": 46.16, "business": 80.80}
EVIDENCE = [      # published delay per affected passenger, for comparison with the assumed burden
    {"hours": 13.7, "what": "passengers on cancelled flights, 2007, modeled", "ref": "Sherry and others, Passenger Trip Delays: 2008 Statistics",
     "url": "https://nextor.umd.edu/files/2019/03/2009_NAS_Sherry-15dzesu.pdf"},
    {"hours": 15.0, "what": "passengers on cancelled flights, 2008, modeled", "ref": "Sherry and others, Passenger Trip Delays: 2008 Statistics",
     "url": "https://nextor.umd.edu/files/2019/03/2009_NAS_Sherry-15dzesu.pdf"},
    {"hours": 7.5, "what": "disrupted passengers, 2007, modeled", "ref": "Barnhart and others, Analysis of Passenger Delays and the Tarmac Delay Rule",
     "url": "https://nextor.umd.edu/files/2019/02/2015_NRS_Barnhart-2dwakqp.pdf"}]
LIMITS = [
    "Modeled passenger time only.",
    "Leaves out airline operating, fuel, crew, maintenance, compensation, rebooking, hotel, missed connection and cargo costs.",
    "The cancellation burden is an assumption of this project, not an FAA value and not an observed delay.",
    "Passenger numbers are monthly averages by airline and route, and count movements rather than unique people.",
    "Events were chosen because capacity fell sharply. They cannot be scaled to a year or to the whole country."]
COMPARISONS = [      # (optimized, baseline). The first is the primary comparison. They overlap and must not be added.
    ("opt_gnn", "arrivals_first"), ("opt_gnn", "original_fcfs"), ("opt_gnn", "opt_climatology"), ("opt_gnn", "opt_none"),
    ("opt_gnn_scenarios", "opt_gnn"), ("opt_lgbm_graph", "arrivals_first")]


def impact(h_base, h_opt, n_base, n_opt, value=VALUES["central"], burden_h=BURDEN_H) -> dict:
    """Dollar value of one comparison. Hours and movements are averages per event."""
    for name, x in (("h_base", h_base), ("h_opt", h_opt), ("n_base", n_base), ("n_opt", n_opt)):
        if x is None or not math.isfinite(x):
            raise ValueError(f"missing passenger data: {name}")
    dh, dn = h_base - h_opt, n_opt - n_base
    gross, burden = value * dh, value * burden_h * dn
    return {"delay_hours_avoided": dh, "extra_cancelled_movements": dn, "gross_usd": gross, "cancellation_usd": burden,
            "net_usd": gross - burden, "break_even_h": break_even(dh, dn)}


def break_even(dh, dn):
    """Hours per cancelled passenger at which the net benefit is zero.

    None unless delay was saved at the price of extra cancellations, since only that trade has a threshold."""
    return dh / dn if dh > 0 and dn > 0 else None


def sensitivity(h_base, h_opt, n_base, n_opt) -> list[dict]:
    """Net benefit for every assumed burden (rows) and FAA value of time (columns)."""
    return [{"burden_h": t, **{f"{k}_usd": impact(h_base, h_opt, n_base, n_opt, v, t)["net_usd"] for k, v in VALUES.items()}}
            for t in BURDENS_H]


def by_strategy(policies, baseline="original_fcfs") -> dict:
    """Passenger time cost of each strategy, and its change from the baseline. Lower is better.

    cost = V * (H + T * N). It includes the ordinary delay of the day, so only differences measure a strategy."""
    def cost(p):
        return -impact(0, policies[p]["pax_delay_h"]["mean"], 0, policies[p]["pax_cancelled"]["mean"])["net_usd"]
    return {p: {"cost_usd": cost(p), "vs_original_usd": cost(p) - cost(baseline)} for p in policies}


def report(replay: dict, dataset: dict) -> dict:
    """The one file behind every dollar figure, computed from the published replay averages."""
    P, out = replay["policies"], []
    for a, b in COMPARISONS:
        x = [P[p][k]["mean"] for k in ("pax_delay_h", "pax_cancelled") for p in (b, a)]
        out.append({"optimized": a, "baseline": b, "passenger_delay_h": {"baseline": x[0], "optimized": x[1]},
                    "cancelled_movements": {"baseline": x[2], "optimized": x[3]}, **impact(*x), "sensitivity": sensitivity(*x),
                    "at_published_delays": [e | {"net_usd": impact(*x, burden_h=e["hours"])["net_usd"]} for e in EVIDENCE]})
    return {"methodology_version": VERSION, "dataset": dataset, "events": replay["episodes"], "days": replay["days"],
            "replications": replay["replications"], "unit": "USD per disruption event, average", "price_year": SOURCE["price_year"],
            "value_of_time": VALUES | {"unit": SOURCE["unit"]}, "cancellation_burden_h": BURDEN_H, "source": SOURCE,
            "limitations": LIMITS, "comparisons": out, "strategies": by_strategy(P)}
