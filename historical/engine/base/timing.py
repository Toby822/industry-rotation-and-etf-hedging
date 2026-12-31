"""Common clock paired bootstrap. Each column is a time series of paired differences."""

import numpy as np


def interval(values, block=63, draws=3000, seed=427):
    v = np.asarray(values, dtype=float)
    if v.ndim == 1:
        v = v[:, None]
    n = len(v)
    assert n > block and np.isfinite(v).all()
    rng = np.random.default_rng(seed)
    nfull, rem = divmod(n, block)
    ext = np.vstack((v, v[:block]))
    cum = np.cumsum(np.vstack((np.zeros((1, v.shape[1])), ext)), axis=0)
    start = rng.integers(n, size=(draws, nfull + 1))
    idx = start[:, :nfull]
    totals = (cum[idx + block] - cum[idx]).sum(1)
    ix = start[:, -1]
    totals += cum[ix + rem] - cum[ix]
    return np.column_stack(
        (v.mean(0), np.quantile(totals / n, [0.025, 0.975], axis=0).T)
    )
