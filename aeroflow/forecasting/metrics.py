"""Metrics and day-block bootstrap comparisons."""
from __future__ import annotations

import numpy as np
from sklearn import metrics as M


def regression(y, p) -> dict:
    e = np.abs(y - p)
    return {"mae": float(e.mean()), "rmse": float(np.sqrt(np.mean((y - p) ** 2))),
            "medae": float(np.median(e)), "r2": float(M.r2_score(y, p)), "n": len(y)}


def ece(y, p, k=15) -> float:
    b = np.clip((p * k).astype(int), 0, k - 1)
    return float(sum(abs(y[b == i].mean() - p[b == i].mean()) * (b == i).mean()
                     for i in range(k) if (b == i).any()))


def classification(y, p, thr=.5) -> dict:
    h = p >= thr
    out = {"brier": float(np.mean((p - y) ** 2)), "ece": ece(y, p), "prevalence": float(y.mean()),
           "precision": float(M.precision_score(y, h, zero_division=0)),
           "recall": float(M.recall_score(y, h, zero_division=0)),
           "f1": float(M.f1_score(y, h, zero_division=0)), "threshold": float(thr), "n": len(y)}
    if 0 < y.mean() < 1:
        out |= {"roc_auc": float(M.roc_auc_score(y, p)), "pr_auc": float(M.average_precision_score(y, p))}
    return out


def pinball(y, p, q) -> float:
    e = y - p
    return float(np.mean(np.maximum(q * e, (q - 1) * e)))


def paired_blocks(loss_a, loss_b, days, reps=2000, seed=0, block=7) -> dict:
    """Mean loss difference a - b with a moving block bootstrap over days."""
    u, inv = np.unique(days, return_inverse=True)
    s = np.bincount(inv, loss_a - loss_b)
    n = np.bincount(inv)
    D = len(u)
    block = min(block, D)
    rng = np.random.default_rng(seed)
    k = int(np.ceil(D / block))
    st = rng.integers(0, D - block + 1, (reps, k))
    ix = (st[..., None] + np.arange(block)).reshape(reps, -1)[:, :D]
    d = s[ix].sum(1) / n[ix].sum(1)
    lo, hi = np.quantile(d, [.025, .975])
    return {"diff": float(s.sum() / n.sum()), "ci95": [float(lo), float(hi)], "days": D, "block_days": block}
