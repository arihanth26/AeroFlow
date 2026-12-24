"""Spatiotemporal graph network: shared GRU encoder, directed message passing, two heads."""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import torch
from torch import nn

from ..graphs.network import inbound_weights

LAGS = (0, 1, 2, 4, 8, 12)


class STGraphNet(nn.Module):
    def __init__(self, f_state, f_static, n, hidden=64, layers=2, use_graph=True, out=2):
        super().__init__()
        self.use_graph = use_graph
        self.emb = nn.Embedding(n, 16)
        self.gru = nn.GRU(f_state, hidden, batch_first=True)
        self.inp = nn.Linear(hidden + f_static + 16, hidden)
        self.msg_in = nn.ModuleList(nn.Linear(hidden, hidden, bias=False) for _ in range(layers))
        self.msg_out = nn.ModuleList(nn.Linear(hidden, hidden, bias=False) for _ in range(layers))
        self.own = nn.ModuleList(nn.Linear(hidden, hidden) for _ in range(layers))
        self.norm = nn.ModuleList(nn.LayerNorm(hidden) for _ in range(layers))
        self.drop = nn.Dropout(.1)
        self.head = nn.Linear(hidden, out)

    def forward(self, seq, static, a_in, a_out):
        B, L, N, F = seq.shape
        _, h = self.gru(seq.permute(0, 2, 1, 3).reshape(B * N, L, F))
        e = self.emb.weight.expand(B, -1, -1)
        x = torch.relu(self.inp(torch.cat([h[-1].reshape(B, N, -1), static, e], -1)))
        for mi, mo, ow, no in zip(self.msg_in, self.msg_out, self.own, self.norm):
            m = ow(x)
            if self.use_graph:
                m = m + mi(a_in @ x) + mo(a_out @ x)
            x = no(x + self.drop(torch.relu(m)))
        return self.head(x)


def train(d: dict, p, fc: dict, seed: int, ckpt: Path, use_graph=True) -> dict:
    torch.manual_seed(seed)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    F = p.state.shape[-1]
    keep = [i for i, g in enumerate(d["group"]) if g != "graph" and i >= F]   # raw graph aggregates excluded
    tr = d["masks"]["train"]
    X = d["X"][..., list(range(F)) + keep]
    fl = X[tr].reshape(-1, X.shape[-1])
    mu, sd = np.nanmean(fl, 0), np.nanstd(fl, 0) + 1e-6
    X = torch.tensor(np.nan_to_num(np.clip((X - mu) / sd, -8, 8)), device=dev)
    yd = np.nan_to_num(d["y"]["delay"]) / 30
    y = torch.tensor(np.stack([yd, np.nan_to_num(d["y"]["congested"])], -1), dtype=torch.float32, device=dev)
    act = torch.tensor(d["y"]["active"], device=dev)
    w = inbound_weights(p.od)
    wo = p.od / np.maximum(p.od.sum(1, keepdims=True), 1)
    a_in, a_out = torch.tensor(w, device=dev), torch.tensor(wo.astype(np.float32), device=dev)
    lags = torch.tensor(LAGS[::-1], device=dev)
    ix = {s: np.nonzero(m & (np.arange(len(m)) >= max(LAGS)))[0] for s, m in d["masks"].items()}
    cut = np.median(ix["val"])
    stop = ix["val"][ix["val"] < cut]
    net = STGraphNet(F, len(keep), p.backlog.shape[1], fc["gnn_hidden"], use_graph=use_graph).to(dev)
    opt = torch.optim.AdamW(net.parameters(), 2e-3, weight_decay=1e-4)
    bs, rng = 128, np.random.default_rng(seed)

    def run(t):
        t = torch.as_tensor(t, device=dev)
        return net(X[t[:, None] - lags][..., :F], X[t][..., F:], a_in, a_out), t

    def loss_of(o, t):
        m = act[t]
        return (nn.functional.l1_loss(o[..., 0][m], y[t][..., 0][m])
                + nn.functional.binary_cross_entropy_with_logits(o[..., 1][m], y[t][..., 1][m]))

    def predict(idx):
        net.eval()
        with torch.no_grad():
            return torch.cat([run(idx[i:i + 512])[0] for i in range(0, len(idx), 512)]).float().cpu().numpy()

    def val_loss():
        net.eval()
        with torch.no_grad():
            ls = [float(loss_of(*run(stop[i:i + 512]))) for i in range(0, len(stop), 512)]
        return float(np.mean(ls))

    start, best, bad, hist, t0 = 0, np.inf, 0, [], time.time()
    if ckpt.exists():
        s = torch.load(ckpt, map_location=dev, weights_only=False)
        net.load_state_dict(s["net"])
        opt.load_state_dict(s["opt"])
        start, best, bad, hist = s["epoch"], s["best"], s["bad"], s["hist"]
        best_w = s["best_w"]
    for ep in range(start, fc["gnn_epochs"]):
        if bad >= fc["gnn_patience"]:
            break
        net.train()
        for b in np.array_split(rng.permutation(ix["train"]), max(1, len(ix["train"]) // bs)):
            o, t = run(b)
            loss = loss_of(o, t)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            nn.utils.clip_grad_norm_(net.parameters(), 1.)
            opt.step()
        v = val_loss()
        hist.append(v)
        bad += 1
        if v < best:
            best, bad = v, 0
            best_w = {k: x.detach().cpu().clone() for k, x in net.state_dict().items()}
        ckpt.parent.mkdir(parents=True, exist_ok=True)
        tmp = ckpt.with_suffix(".tmp")
        torch.save({"net": net.state_dict(), "opt": opt.state_dict(), "epoch": ep + 1, "best": best,
                    "bad": bad, "hist": hist, "best_w": best_w}, tmp)
        tmp.replace(ckpt)
    net.load_state_dict(best_w)
    out = {}
    for s in ("val", "test"):
        full = np.full((*p.backlog.shape, 2), np.nan, np.float32)
        full[ix[s]] = predict(ix[s])
        for k, target in enumerate(("delay", "congested")):
            m = d["masks"][s][:, None] & d["y"]["active"] & np.isfinite(d["y"][target])
            z = full[..., k][m]
            out[target, s] = np.maximum(z * 30, 0) if k == 0 else 1 / (1 + np.exp(-z))
    return {"pred": out, "history": hist, "device": dev, "seconds": time.time() - t0,
            "parameters": sum(q.numel() for q in net.parameters())}
