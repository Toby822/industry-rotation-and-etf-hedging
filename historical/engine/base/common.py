"""Shared trading calendar and arithmetic conventions."""

from pathlib import Path
import pandas as pd
import numpy as np
from timing import interval

O = Path("results")
O.mkdir(exist_ok=True)


def read(f):
    p = pd.read_csv(Path("inputs") / f, index_col=0, parse_dates=True)
    assert p.index.is_monotonic_increasing and p.index.is_unique and (p > 0).all().all()
    return p


def emit(f, rows):
    df = pd.DataFrame(rows)
    df.to_csv(O / (f + ".csv"), index=False, float_format="%.11g")
    return df


def costs(before, target, rate):
    # Fractions of pretrade NAV. Cash is implicit, so pass only traded instruments.
    net = 1.0
    for j in range(9):
        trade = target * net - before
        net = 1 - rate * np.abs(trade).sum()
    delta = net * target - before
    assert abs(net + rate * np.abs(delta).sum() - 1) < 1e-12
    return delta, net


def perf(r, turn):
    a = np.asarray(r)
    v = np.r_[1.0, (1 + a).cumprod()]
    return dict(
        sessions=len(a),
        total=100 * (v[-1] - 1),
        cagr=100 * (v[-1] ** (252 / len(a)) - 1),
        vol=100 * a.std(ddof=1) * np.sqrt(252),
        drawdown=100 * (v / np.maximum.accumulate(v) - 1).min(),
        turnover=252 * np.mean(turn),
        sr0=np.sqrt(252) * a.mean() / a.std(ddof=1) if a.std() > 1e-10 else np.nan,
    )


def slices(index):
    return {
        "validation": (index.year >= 2015) & (index.year <= 2019),
        "test": (index.year >= 2020) & (index.year <= 2025),
        "later": index.year == 2026,
    }


def bands(v, blocks, labels, **fields):
    result = []
    for b in blocks:
        for lab, (mu, lo, hi) in zip(labels, interval(v, b), strict=True):
            result.append(dict(**fields, measure=lab, block=b, mean=mu, lo=lo, hi=hi))
    return result
