"""Assemble leakage-safe design matrices from the airport panel."""
from __future__ import annotations

import numpy as np

from ..features import panel as P
from ..graphs import network


def assemble(p: P.Panel, wx: np.ndarray | None, h: int, train_end: str, val_end: str) -> dict:
    T, N = p.backlog.shape
    masks = P.split_masks(p.times, train_end, val_end, h)
    y = P.targets(p, h, masks["train"])
    fut, fn = P.known_future(p, h)
    aid = np.broadcast_to(np.arange(N, dtype=np.float32)[None, :, None], (T, N, 1))
    blocks = [("temporal", np.concatenate([p.state, fut, aid], -1), p.names + fn + ["airport_id"])]
    if wx is not None:
        from ..data.weather import FIELDS
        blocks.append(("weather", wx, FIELDS))
    g, gn = network.neighbour_features(p.state, p.names, p.od)
    c = network.centrality(network.build(p.codes, p.od))
    cen = np.array([[c[k][a] for k in ("pagerank", "betweenness")] for a in p.codes], np.float32)
    blocks.append(("graph", np.concatenate([g, np.broadcast_to(cen, (T, N, 2))], -1),
                   gn + ["pagerank", "betweenness"]))
    X = np.concatenate([b for _, b, _ in blocks], -1).astype(np.float32)
    names = [n for *_, ns in blocks for n in ns]
    grp = [g for g, _, ns in blocks for _ in ns]
    return {"X": X, "names": names, "group": grp, "y": y, "masks": masks}


def flat(d: dict, split: str, target: str, cols=None):
    m = d["masks"][split][:, None] & d["y"]["active"] & np.isfinite(d["y"][target])
    X = d["X"][m]
    if cols is not None:
        X = X[:, cols]
    return X, d["y"][target][m], np.nonzero(m)
