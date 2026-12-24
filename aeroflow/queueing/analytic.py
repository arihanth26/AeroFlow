"""Stationary reference queues. Unstable systems return None, never a finite wait."""
from __future__ import annotations

import math


def mmc(lam: float, mu: float, c: int = 1) -> dict:
    if lam < 0 or mu <= 0 or c < 1:
        raise ValueError("need lam >= 0, mu > 0, c >= 1")
    rho = lam / (c * mu)
    if rho >= 1:
        return {"rho": rho, "stable": False, "Lq": None, "Wq": None, "W": None, "L": None, "p_wait": None}
    a = lam / mu
    # Erlang B recursion, then Erlang C, avoids factorial overflow.
    b = 1.0
    for k in range(1, c + 1):
        b = a * b / (k + a * b)
    pw = b / (1 - rho * (1 - b))
    wq = pw / (c * mu - lam)
    return {"rho": rho, "stable": True, "p_wait": pw, "Wq": wq, "Lq": lam * wq, "W": wq + 1 / mu,
            "L": lam * (wq + 1 / mu)}


def mmc_wait_quantile(lam, mu, c, q) -> float | None:
    r = mmc(lam, mu, c)
    if not r["stable"]:
        return None
    return max(0.0, math.log(r["p_wait"] / (1 - q)) / (c * mu - lam)) if r["p_wait"] > 0 else 0.0


def mg1(lam: float, mean_s: float, scv: float) -> dict:
    """Pollaczek-Khinchine. scv is the squared coefficient of variation of service time."""
    rho = lam * mean_s
    if rho >= 1:
        return {"rho": rho, "stable": False, "Lq": None, "Wq": None}
    wq = rho * mean_s * (1 + scv) / (2 * (1 - rho))
    return {"rho": rho, "stable": True, "Wq": wq, "Lq": lam * wq}


def fluid(arrivals, capacity, q0=0.0):
    """Deterministic time-varying backlog by period."""
    q, out = q0, []
    for a, c in zip(arrivals, capacity, strict=True):
        q = max(0.0, q + a - c)
        out.append(q)
    return out
