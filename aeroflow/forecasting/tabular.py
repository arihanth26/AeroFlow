"""Baselines and LightGBM models over nested feature groups."""
from __future__ import annotations

import lightgbm as lgb
import numpy as np
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from . import metrics
from .data import flat

GROUPS = {"lgbm_temporal": ["temporal"], "lgbm_weather": ["temporal", "weather"],
          "lgbm_graph": ["temporal", "weather", "graph"]}
QS = (.05, .5, .95)


def baselines(d: dict, seed: int, cap: int = 300_000) -> dict:
    """Predictions for val and test from historical average, persistence and linear models."""
    names, out = d["names"], {}
    hr, dw, ap = (names.index(k) for k in ("local_hour", "day_of_week", "airport_id"))
    for target in ("delay", "congested"):
        X, y, _ = flat(d, "train", target)

        def key(Z):
            return (Z[:, ap] * 168 + Z[:, dw] * 24 + np.floor(Z[:, hr])).astype(int)

        k, K = key(X), int(X[:, ap].max() + 1) * 168
        mu = y.mean()
        table = (np.bincount(k, y, K) + 5 * mu) / (np.bincount(k, minlength=K) + 5)
        sub = np.random.default_rng(seed).permutation(len(y))[:cap]
        lin = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                            Ridge(10.) if target == "delay" else LogisticRegression(max_iter=300))
        lin.fit(X[sub], y[sub])
        for s in ("val", "test"):
            Z, _, _ = flat(d, s, target)
            if target == "delay":
                pers, lp = Z[:, names.index("dep_delay_1h")], lin.predict(Z)
            else:
                thr = d["y"]["threshold"][Z[:, ap].astype(int)]
                pers, lp = (Z[:, names.index("backlog")] >= thr).astype(float), lin.predict_proba(Z)[:, 1]
            out[target, "historical", s] = table[key(Z)]
            out[target, "persistence", s] = pers
            out[target, "linear", s] = lp
    return out


def _params(rng, trial: int) -> dict:
    if trial == 0:
        return {"num_leaves": 63, "learning_rate": .06, "min_child_samples": 200, "colsample_bytree": .8,
                "reg_lambda": 1.}
    return {"num_leaves": int(rng.choice([31, 63, 127, 255])), "learning_rate": float(rng.choice([.03, .06, .1])),
            "min_child_samples": int(rng.choice([50, 200, 800])),
            "colsample_bytree": float(rng.choice([.5, .7, .9])), "reg_lambda": float(rng.choice([.1, 1., 10.]))}


def fit_group(d: dict, name: str, fc: dict, seed: int) -> dict:
    """Bounded random search. The search set is the first half of validation;
    the second half is the selection set, so tuning does not touch model selection."""
    cols = [i for i, g in enumerate(d["group"]) if g in GROUPS[name]]
    names = [d["names"][i] for i in cols]
    res = {"features": names, "models": {}, "pred": {}, "trials": {}}
    rng = np.random.default_rng(seed)
    for target in ("delay", "congested"):
        X, y, _ = flat(d, "train", target, cols)
        V, yv, (tv, _) = flat(d, "val", target, cols)
        half = tv < np.median(np.unique(tv))
        if len(y) > fc["max_train_rows"]:
            s = np.sort(rng.permutation(len(y))[:fc["max_train_rows"]])
            X, y = X[s], y[s]
        base = {"objective": "l1" if target == "delay" else "binary", "verbosity": -1, "seed": seed,
                "metric": "l1" if target == "delay" else "binary_logloss",
                "bagging_fraction": .8, "bagging_freq": 1, "feature_pre_filter": False}
        ds = lgb.Dataset(X, y, categorical_feature=[names.index("airport_id")],
                         feature_name=names, free_raw_data=False)
        dv = ds.create_valid(V[half], yv[half])
        best, trials = None, []
        for t in range(fc["lgbm_trials"]):
            hp = _params(rng, t)
            m = lgb.train(base | hp, ds, fc["lgbm_rounds"], valid_sets=[dv],
                          callbacks=[lgb.early_stopping(50, verbose=False)])
            sc = float(next(iter(m.best_score["valid_0"].values())))
            trials.append({**hp, "score": sc, "rounds": m.best_iteration})
            if best is None or sc < best[0]:
                best = (sc, m, hp)
        res["models"][target], res["trials"][target] = best[1], trials
        T, _, _ = flat(d, "test", target, cols)
        res["pred"][target, "val"], res["pred"][target, "test"] = best[1].predict(V), best[1].predict(T)
        if target == "delay" and name == "lgbm_graph":
            qv, qt = [], []
            for q in QS:
                m = lgb.train(base | best[2] | {"objective": "quantile", "alpha": q, "metric": "quantile"}, ds,
                              fc["lgbm_rounds"], valid_sets=[dv],
                              callbacks=[lgb.early_stopping(50, verbose=False)])
                qv.append(m.predict(V))
                qt.append(m.predict(T))
            res["interval"] = conformal(np.sort(np.stack(qv, 1), 1), yv, ~half, np.sort(np.stack(qt, 1), 1))
    return res


def conformal(qv, yv, cal, qt, level=.9) -> dict:
    """Split conformalized quantile regression calibrated on the selection half."""
    s = np.maximum(qv[cal, 0] - yv[cal], yv[cal] - qv[cal, 2])
    n = len(s)
    w = float(np.quantile(s, min(1., np.ceil((n + 1) * level) / n)))
    return {"width": w, "lo": np.maximum(qt[:, 0] - w, 0), "mid": qt[:, 1], "hi": qt[:, 2] + w,
            "raw_lo": qt[:, 0], "raw_hi": qt[:, 2]}


def score(target, y, p) -> dict:
    return metrics.regression(y, p) if target == "delay" else metrics.classification(y, np.clip(p, 0, 1))
