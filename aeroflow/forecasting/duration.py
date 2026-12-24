"""How much longer will a capacity loss last?

An episode is a run of half hours in which a queue binds and the airport moves 80 percent or less of its nominal
rate. It ends at the first of two consecutive half hours above that level. This is a congestion episode seen
through throughput. It is not a record of when a runway physically closed or opened.

Decisions are made at half hour t from what is known at t. The remaining time counts half hours from t. Episodes
still running when the observation window ends are right censored: only a lower bound is known."""
from __future__ import annotations

import numpy as np

from .capacity import LEADS

LOW, HORIZON = .8, 24            # share of nominal capacity, and the longest remaining time tracked (12 hours)
QUANTILES = (.1, .5, .9)


def targets(cap: dict, mask: np.ndarray) -> dict:
    """Rows where a loss is visible at t, with time since it began, time left and whether the end was seen."""
    T, N = cap["ratio"].shape
    low, known = cap["ratio"] <= LOW, cap["known"] <= LOW
    clear = ~low
    end = clear & np.concatenate([clear[1:], np.ones((1, N), bool)])        # first of two clear half hours
    ahead = np.full((T + 1, N), 10 ** 6)
    for t in range(T - 1, -1, -1):
        ahead[t] = np.where(end[t], 0, ahead[t + 1] + 1)
    run = np.zeros((T, N), int)
    gap = np.zeros(N, int)
    for t in range(1, T):                                                   # one clear half hour does not end a run
        gap = np.where(known[t], 0, gap + 1)
        run[t] = np.where(known[t], run[t - 1] + 1, np.where(gap <= 1, run[t - 1], 0))
    t, j = np.nonzero(known & mask[:, None])
    left = ahead[t, j]
    return {"t": t, "j": j, "elapsed": run[t, j], "left": np.minimum(left, HORIZON), "seen": left < HORIZON,
            "now": cap["known"][t, j]}


def table(X, r):
    return np.column_stack([X[r["t"], r["j"]], r["j"], r["elapsed"], r["now"]]).astype(np.float32)


def km_by_elapsed(tr: dict, bins=(1, 2, 4, 8, 16)) -> dict:
    """Kaplan-Meier survival of the time left, for groups of elapsed time. Handles censoring."""
    g, out = np.digitize(tr["elapsed"], bins), {}
    for k in range(len(bins) + 1):
        m = g == k
        if m.sum() < 50:
            m = np.ones(len(g), bool)
        s, S = 1.0, []
        for h in range(HORIZON):
            risk = (tr["left"][m] >= h).sum()
            s *= 1 - ((tr["left"][m] == h) & tr["seen"][m]).sum() / max(1, risk)
            S.append(s)
        out[k] = np.array(S)
    return {"bins": bins, "S": out}


def fit(X, cap, sp, seed: int, rounds=600) -> dict:
    """Survival curves [rows, HORIZON], the chance the loss is still on during each future half hour."""
    import lightgbm as lgb
    tr, st = targets(cap, sp["train"]), targets(cap, sp["stop"])
    base = {"num_leaves": 31, "learning_rate": .05, "min_child_samples": 200, "colsample_bytree": .7,
            "bagging_fraction": .8, "bagging_freq": 1, "verbosity": -1, "seed": seed}
    cat = [X.shape[-1]]
    Q = {}
    A, B = table(X, tr), table(X, st)
    for q in QUANTILES:
        d = lgb.Dataset(A, tr["left"], categorical_feature=cat, free_raw_data=False)
        Q[q] = lgb.train(base | {"objective": "quantile", "alpha": q}, d, rounds, callbacks=[lgb.early_stopping(40, verbose=False)],
                         valid_sets=[d.create_valid(B, st["left"])])

    def person_period(F, r):
        n = np.minimum(r["left"], HORIZON - 1) + 1
        i = np.repeat(np.arange(len(n)), n)
        h = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
        return np.column_stack([F[i], h]).astype(np.float32), ((h == r["left"][i]) & r["seen"][i]).astype(float)
    ph, y = person_period(A, tr)
    d = lgb.Dataset(ph, y, categorical_feature=cat)
    vh, vy = person_period(B, st)
    H = lgb.train(base | {"objective": "binary"}, d, rounds, valid_sets=[d.create_valid(vh, vy)],
                  callbacks=[lgb.early_stopping(40, verbose=False)])
    km = km_by_elapsed(tr)
    flat = float(np.minimum(tr["left"], HORIZON).mean())
    out = {}
    for name in ("allval", "val", "test"):
        r = targets(cap, sp[name])
        F = table(X, r)
        haz = H.predict(np.column_stack([np.repeat(F, HORIZON, 0), np.tile(np.arange(HORIZON), len(F))])).reshape(-1, HORIZON)
        S = np.cumprod(1 - haz, 1)
        K = np.stack([km["S"][k] for k in np.digitize(r["elapsed"], km["bins"])]) if len(F) else S
        q = np.sort(np.stack([np.clip(Q[a].predict(F), 0, HORIZON) for a in QUANTILES], 1), 1)
        out[name] = r | {"survival": S, "history": K, "quantiles": q, "flat": np.full(len(F), flat)}
    return out | {"train_rows": len(A), "train_censored": float((~tr["seen"]).mean())}


def median_time(S):
    return np.where((S <= .5).any(1), (S <= .5).argmax(1), HORIZON).astype(float)


def score(r: dict, hubs: int) -> dict:
    """Errors in minutes on rows whose end was observed, calibration of the chance of recovery on all rows."""
    m = r["j"] < hubs
    seen = m & r["seen"]
    y = r["left"] * 30.
    pred = {"train_mean": r["flat"] * 30, "history_by_elapsed": median_time(r["history"]) * 30,
            "lgbm_quantile": r["quantiles"][:, 1] * 30, "lgbm_survival": median_time(r["survival"]) * 30}
    groups = {"all": seen, "first_hour": seen & (r["elapsed"] <= 2), "after_two_hours": seen & (r["elapsed"] > 4),
              "severe": seen & (r["now"] <= .5)}
    out = {"rows": int(m.sum()), "censored": float((~r["seen"][m]).mean()) if m.any() else 0., "models": {}}
    for k, p in pred.items():
        out["models"][k] = {g: {"n": int(s.sum()), "mae": float(np.abs(p - y)[s].mean()), "median_ae": float(np.median(np.abs(p - y)[s]))}
                            for g, s in groups.items() if s.any()}
    q = r["quantiles"] * 30
    if seen.any():
        e = y[seen, None] - q[seen]
        a = np.array(QUANTILES)
        out["pinball"] = dict(zip(map(str, QUANTILES), np.maximum(a * e, (a - 1) * e).mean(0).tolist()))
        out["coverage80"] = float(((y >= q[:, 0]) & (y <= q[:, 2]))[seen].mean())
        out["width80_min"] = float((q[:, 2] - q[:, 0])[seen].mean())
    out["still_down"] = {}
    for h in (2, 4, 8):                       # is the loss still on after 1, 2 and 4 hours?
        z = (r["left"] >= h).astype(float)[m]
        if len(z):
            out["still_down"][f"{h // 2}h"] = {"observed": float(z.mean())} | {
                k: {"mean": float(r[k][m, h - 1].mean()), "brier": float(((r[k][m, h - 1] - z) ** 2).mean())}
                for k in ("history", "survival")}
    return out


def paths(shape, r: dict, kind: str) -> np.ndarray:
    """Capacity ratio forecasts for the optimizer. Rows with no visible loss stay NaN, which means nominal."""
    out = np.full((*shape, LEADS), np.nan, np.float32)
    now = r["now"][:, None]
    if kind == "dur_quantile":
        on = np.arange(LEADS)[None] < np.maximum(1, np.round(r["quantiles"][:, 1:2]))
    else:
        on = r["survival" if kind == "dur_survival" else "history"][:, :LEADS]
    out[r["t"], r["j"]] = 1 - on * (1 - now)
    return out
