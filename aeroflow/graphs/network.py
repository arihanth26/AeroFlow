"""Airport network statistics. All weights come from the training period only."""
from __future__ import annotations

import networkx as nx
import numpy as np


def build(codes, od) -> nx.DiGraph:
    g = nx.DiGraph()
    g.add_nodes_from(codes)
    for i, j in zip(*np.nonzero(od)):
        g.add_edge(codes[i], codes[j], flights=float(od[i, j]), cost=1.0 / float(od[i, j]))
    return g


def centrality(g: nx.DiGraph) -> dict[str, dict]:
    n = g.number_of_nodes()
    return {
        "traffic": {v: g.in_degree(v, "flights") + g.out_degree(v, "flights") for v in g},
        "degree": nx.degree_centrality(g) if n > 1 else {v: 0. for v in g},
        "pagerank": nx.pagerank(g, weight="flights"),
        "betweenness": nx.betweenness_centrality(g, weight="cost"),
        "closeness": nx.closeness_centrality(g),
    }


def efficiency(g: nx.DiGraph) -> float:
    n = g.number_of_nodes()
    if n < 2:
        return 0.0
    tot = sum(1 / d for _, ds in nx.all_pairs_shortest_path_length(g) for d in ds.values() if d)
    return tot / (n * (n - 1))


def analyse(codes, od) -> dict:
    g = build(codes, od)
    c = centrality(g)
    base = efficiency(g)
    total = sum(d["flights"] for *_, d in g.edges(data=True)) or 1.0
    removal = {}
    for v in codes:
        h = g.copy()
        h.remove_node(v)
        kept = sum(d["flights"] for *_, d in h.edges(data=True))
        removal[v] = {"efficiency_loss": base - efficiency(h), "flight_share_lost": 1 - kept / total,
                      "components": nx.number_strongly_connected_components(h)}
    und = nx.Graph()
    und.add_nodes_from(codes)
    for a, b, d in g.edges(data=True):
        und.add_edge(a, b, flights=und.get_edge_data(a, b, {"flights": 0})["flights"] + d["flights"])
    comm = [sorted(x) for x in nx.community.louvain_communities(und, weight="flights", seed=0)] \
        if und.number_of_edges() else [[v] for v in codes]
    rank = {k: sorted(codes, key=lambda v: (-m[v], v)) for k, m in c.items()}
    return {"nodes": len(codes), "edges": g.number_of_edges(), "efficiency": base,
            "strong_components": nx.number_strongly_connected_components(g),
            "centrality": c, "ranking": rank, "removal": removal, "communities": comm}


def inbound_weights(od: np.ndarray) -> np.ndarray:
    """Row i holds the share of i's inbound flights arriving from each origin."""
    w = od.T.copy()
    np.fill_diagonal(w, 0)
    return (w / np.maximum(w.sum(1, keepdims=True), 1)).astype(np.float32)


def neighbour_features(state, names, od, pick=("dep_delay_1h", "arr_delay_1h", "backlog", "cancel_1h",
                                               "backlog_change_1h")):
    w = inbound_weights(od)
    w2 = w @ w
    np.fill_diagonal(w2, 0)
    ix = [names.index(p) for p in pick]
    x = state[..., ix]
    up = np.einsum("ij,tjf->tif", w, x)
    up2 = np.einsum("ij,tjf->tif", w2, x)
    net = np.broadcast_to(x.mean(1, keepdims=True), x.shape)
    lab = [f"{s}_{p}" for s in ("upstream", "upstream2", "network") for p in pick]
    return np.concatenate([up, up2, net], -1).astype(np.float32), lab
