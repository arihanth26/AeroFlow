"""Synthetic test instances only."""
import numpy as np
import pytest

from aeroflow.simulation.engine import Instance


def congested(seed=0, n=520, factor=.45):
    r, A, legs = np.random.default_rng(seed), 6, []
    for k in range(n // 4):
        t, at = r.uniform(0, 300), int(r.integers(0, A))
        for _ in range(4):
            to = 0 if at != 0 and r.random() < .55 else int(r.integers(0, A))
            to = (at + 1) % A if to == at else to
            du = r.uniform(60, 200)
            legs.append((t, at, to, du, k))
            t, at = t + du + 45, to
    legs.sort()
    last, prev = {}, []
    for i, c in enumerate(legs):
        prev.append(last.get(c[4], -1))
        last[c[4]] = i
    s, o, d, du = (np.array([c[j] for c in legs]) for j in range(4))
    nom = np.array([44.] + [60.] * (A - 1))
    cap = np.repeat(nom[:, None], 160, 1)
    cap[0, 12:28] *= factor
    return Instance(o, d, s, du, np.array(prev), np.ones(len(s)), cap, list("HABCDE"), turn=30.,
                    disrupted=(0,), d_start=180.), nom


@pytest.fixture
def busy():
    return congested()
