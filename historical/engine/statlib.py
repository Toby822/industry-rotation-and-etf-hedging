"""One clock per paired comparison. Trading rules never call bootstrapping."""

from pathlib import Path
import pandas as pd, numpy as np

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
BASE = ROOT / "base"
OUT = ROOT / "results"
OUT.mkdir(exist_ok=True)


def write(name, rows, compact=False):
    a = pd.DataFrame(rows)
    a.to_csv(
        OUT / (name + ".csv" + (".gz" if compact else "")),
        index=False,
        float_format="%.11g",
        compression={"method": "gzip", "mtime": 0} if compact else None,
    )
    return a


def boot(values, block, draws=5000):
    v = np.asarray(values, dtype=float)
    if v.ndim == 1:
        v = v[:, None]
    n = len(v)
    assert n > block and np.isfinite(v).all()
    rng = np.random.default_rng(119)
    b, r = divmod(n, block)
    p = np.vstack(
        [np.zeros((1, v.shape[1])), np.cumsum(np.vstack([v, v[:block]]), axis=0)]
    )
    a = rng.integers(0, n, size=(draws, b + 1))
    q = (p[a[:, :b] + block] - p[a[:, :b]]).sum(1)
    return (q + p[a[:, b] + r] - p[a[:, b]]) / n


def ci(x):
    l, h = np.quantile(x, [0.025, 0.975])
    return dict(lo=l, hi=h)


def cost(prev, goal, bps):
    k = bps / 1e4
    # fee expressed as fraction of pretrade capital, computed from postcost targets
    wealth = 1.0
    for _ in range(7):
        wealth = 1 - k * abs(wealth * goal - prev).sum()
    turn = abs(wealth * goal - prev).sum()
    assert abs(1 - wealth - turn * k) < 1e-11
    return turn, wealth
