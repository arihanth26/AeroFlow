"""Forecast how much runway capacity a congested airport will have over the next eight hours.

Capacity is not recorded. We use THROUGHPUT-IMPLIED capacity: when many flights are waiting, realized
movements per hour show what the airport could serve. When few are waiting, throughput only reflects
demand, so capacity is taken as nominal. The proxy is a lower bound: movements can also be low because
aircraft or crews are missing, or because an airline cancelled flights.
"""
from __future__ import annotations

import time

import numpy as np

LEADS = 16          # half-hour bins, so eight hours
FLOOR = .1


def implied(p, nominal: np.ndarray, train: np.ndarray, min_queue: int = 8) -> dict:
    """ratio[t, j]: capacity over the hour from t as a share of nominal, 1 when no queue binds."""
    T, N = p.backlog.shape
    hour = np.zeros((T, N), np.float32)
    hour[:-1] = p.moves[:-1] + p.moves[1:]
    hour[-1] = p.moves[-1] * 2
    thr = np.maximum(min_queue, np.quantile(p.backlog[train], .95, axis=0))
    low = np.maximum(min(5, min_queue), np.quantile(p.backlog[train], .90, axis=0))
    after = np.concatenate([p.backlog[1:], p.backlog[-1:]])
    binding = after >= thr
    raw = np.clip(hour / nominal, FLOOR, 1)
    ratio = np.where(binding, raw, 1).astype(np.float32)
    # What an observer knows at t: movements in the hour that just ended, and the backlog now.
    known = np.ones((T, N), np.float32)
    known[2:] = np.where(p.backlog[2:] >= thr, raw[:-2], 1)
    return {"ratio": ratio, "known": known, "active": p.backlog >= low, "binding": binding, "threshold": thr}


def future(ratio: np.ndarray, t: np.ndarray, j: np.ndarray) -> np.ndarray:
    """Targets for leads 0..LEADS-1. Rows whose window runs past the data must be excluded by the caller."""
    return ratio[t[:, None] + np.arange(LEADS), j[:, None]]


def splits(times, train_end, val_end) -> dict:
    end = times + np.timedelta64((LEADS + 2) * 30, "m")
    a, b = np.datetime64(train_end), np.datetime64(val_end)
    ok = np.arange(len(times)) + LEADS + 2 < len(times)
    warm = times >= times[0] + np.timedelta64(1440, "m")
    val = ok & (times >= a) & (end < b)
    mid = a + (b - a) // 2
    # First half of validation stops training. Second half chooses models and gives error samples.
    return {"train": ok & warm & (end < a), "stop": val & (end < mid), "val": val & (times >= mid), "allval": val,
            "test": ok & (times >= b)}


def design(p, wx, cap: dict) -> dict:
    """Inputs known at t: the airport state, its schedule ahead, weather, known capacity and upstream state."""
    from ..features import panel as P
    from ..graphs import network
    T, N = p.backlog.shape
    fut, fn = P.known_future(p, 0)
    lags = np.stack([np.concatenate([np.ones((k, N), np.float32), cap["known"][:T - k]]) if k else cap["known"]
                     for k in (0, 2, 4, 8)], -1)
    ahead = np.stack([sum(np.concatenate([(p.sched_dep + p.sched_arr)[k:], np.zeros((k, N), np.float32)])
                          for k in range(a, a + 4)) for a in (0, 4, 8, 12)], -1)
    local = [p.state, fut, lags, ahead] + ([] if wx is None else [np.nan_to_num(wx, nan=-1.)])
    names = p.names + fn + [f"capacity_lag{k}" for k in (0, 1, 2, 4)] + [f"schedule_h{k}" for k in (0, 2, 4, 6)]
    if wx is not None:
        from ..data.weather import FIELDS
        names = names + FIELDS
    g, gn = network.neighbour_features(p.state, p.names, p.od)
    w = network.inbound_weights(p.od)
    cg = np.stack([cap["known"] @ w.T, np.broadcast_to(cap["known"].mean(1, keepdims=True), (T, N))], -1)
    return {"local": np.concatenate(local, -1).astype(np.float32), "local_names": names,
            "graph": np.concatenate([g, cg], -1).astype(np.float32), "graph_names": gn + ["upstream_cap", "network_cap"]}


def rows(mask, active):
    return np.nonzero(mask[:, None] & active)


def climatology(cap, sp) -> np.ndarray:
    """Average future by lead, given the currently known ratio. Returns [bucket, lead]."""
    t, j = rows(sp["train"], cap["active"])
    b = np.minimum((cap["known"][t, j] * 10).astype(int), 10)
    y = future(cap["ratio"], t, j)
    allm = y.mean(0)
    return np.stack([(y[b == k].sum(0) + 20 * allm) / ((b == k).sum() + 20) for k in range(11)])


def climatology_predict(table, cap):
    return table[np.minimum((cap["known"] * 10).astype(int), 10)].astype(np.float32)


def fit_lgbm(d, cap, sp, use_graph: bool, seed: int, rounds=1200) -> np.ndarray:
    """One model over all leads with the lead as an input. Returns [T, N, LEADS] for active rows, else NaN."""
    import lightgbm as lgb
    X = np.concatenate([d["local"], d["graph"]], -1) if use_graph else d["local"]
    T, N, F = X.shape

    def table(mask, cap_rows=None):
        t, j = rows(mask, cap["active"])
        if cap_rows and len(t) > cap_rows:
            s = np.random.default_rng(seed).choice(len(t), cap_rows, replace=False)
            t, j = t[s], j[s]
        A = np.repeat(np.concatenate([X[t, j], j[:, None].astype(np.float32)], 1), LEADS, 0)
        return np.concatenate([A, np.tile(np.arange(LEADS, dtype=np.float32), len(t))[:, None]], 1), t, j
    A, t, j = table(sp["train"], 90_000)
    ds = lgb.Dataset(A, future(cap["ratio"], t, j).ravel(), categorical_feature=[F])
    B, t2, j2 = table(sp["stop"])
    m = lgb.train({"objective": "l2", "num_leaves": 63, "learning_rate": .05, "min_child_samples": 400,
                   "colsample_bytree": .7, "bagging_fraction": .8, "bagging_freq": 1, "verbosity": -1, "seed": seed},
                  ds, rounds, valid_sets=[ds.create_valid(B, future(cap["ratio"], t2, j2).ravel())],
                  callbacks=[lgb.early_stopping(40, verbose=False)])
    del A, B
    out = np.full((T, N, LEADS), np.nan, np.float32)
    for k in ("allval", "test"):
        C, t, j = table(sp[k])
        out[t, j] = np.clip(m.predict(C), FLOOR, 1).reshape(-1, LEADS)
    return out


def fit_gnn(d, p, cap, sp, use_graph: bool, seed: int, epochs=40, hidden=96, patience=6) -> tuple[np.ndarray, dict]:
    """Same network with or without edges. Loss counts congested airports only."""
    import torch
    from torch import nn

    from ..graphs.network import inbound_weights
    from .gnn import LAGS, STGraphNet
    torch.manual_seed(seed)
    dev, t0 = ("cuda" if torch.cuda.is_available() else "cpu"), time.time()
    F = p.state.shape[-1] + 1
    X = np.concatenate([p.state, cap["known"][..., None], d["local"][..., p.state.shape[-1]:]], -1)
    fl = X[sp["train"]].reshape(-1, X.shape[-1])
    mu, sd = fl.mean(0), fl.std(0) + 1e-6
    X = torch.tensor(np.clip((X - mu) / sd, -8, 8), dtype=torch.float32, device=dev)
    R = torch.tensor(cap["ratio"], device=dev)
    act = torch.tensor(cap["active"], device=dev)
    a_in = torch.tensor(inbound_weights(p.od), device=dev)
    a_out = torch.tensor((p.od / np.maximum(p.od.sum(1, keepdims=True), 1)).astype(np.float32), device=dev)
    lags, lead = torch.tensor(LAGS[::-1], device=dev), torch.arange(LEADS, device=dev)
    some = cap["active"].any(1) & (np.arange(len(p.times)) >= max(LAGS))
    ix = {k: np.nonzero(sp[k] & some)[0] for k in ("train", "stop", "allval", "test")}
    net = STGraphNet(F, X.shape[-1] - F, p.backlog.shape[1], hidden, use_graph=use_graph, out=LEADS).to(dev)
    opt = torch.optim.AdamW(net.parameters(), 1.5e-3, weight_decay=1e-3)
    rng = np.random.default_rng(seed)

    def run(t):
        t = torch.as_tensor(t, device=dev)
        return torch.sigmoid(net(X[t[:, None] - lags][..., :F], X[t][..., F:], a_in, a_out)), t

    def loss(o, t):
        y = R[t[:, None] + lead].permute(0, 2, 1)
        return ((o - y) ** 2)[act[t]].mean()

    best, bad, hist, keep = np.inf, 0, [], None
    for _ in range(epochs):
        net.train()
        for b in np.array_split(rng.permutation(ix["train"]), max(1, len(ix["train"]) // 128)):
            z = loss(*run(b))
            opt.zero_grad(set_to_none=True)
            z.backward()
            nn.utils.clip_grad_norm_(net.parameters(), 1.)
            opt.step()
        net.eval()
        with torch.no_grad():
            v = float(np.mean([float(loss(*run(b))) for b in np.array_split(ix["stop"], max(1, len(ix["stop"]) // 256))]))
        hist.append(v)
        bad += 1
        if v < best:
            best, bad, keep = v, 0, {k: x.detach().clone() for k, x in net.state_dict().items()}
        if bad >= patience:
            break
    net.load_state_dict(keep)
    net.eval()
    out = np.full((*p.backlog.shape, LEADS), np.nan, np.float32)
    with torch.no_grad():
        for k in ("allval", "test"):
            for b in np.array_split(ix[k], max(1, len(ix[k]) // 256)):
                out[b] = np.clip(run(b)[0].cpu().numpy(), FLOOR, 1)
    out[~cap["active"]] = np.nan
    return out, {"device": dev, "seconds": time.time() - t0, "epochs": len(hist), "stop_loss": best}


def score(pred, cap, mask, hubs=None) -> dict:
    act = cap["active"].copy()
    if hubs is not None:
        act[:, [j for j in range(act.shape[1]) if j not in set(hubs)]] = False
    t, j = rows(mask, act)
    e = pred[t, j] - future(cap["ratio"], t, j)
    return {"rmse": float(np.sqrt((e ** 2).mean())), "mae": float(np.abs(e).mean()), "bias": float(e.mean()),
            "rmse_by_lead": np.sqrt((e ** 2).mean(0)).tolist(), "n": len(t)}
