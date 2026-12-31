"""Fit annually using the latest 120 fully observed industry months only."""

import numpy as np, pandas as pd
from scipy.stats import rankdata
from sklearn.ensemble import RandomForestRegressor
from statlib import BASE, DATA, OUT, write
from concurrent.futures import ThreadPoolExecutor


def panel(key):
    if key == "ETF":
        p = (
            pd.read_csv(BASE / "inputs/funds.csv", index_col=0, parse_dates=[0])
            .drop(columns="^VIX")
            .loc[:"2026-01-06"]
        )
        reserve = p.pop("SHY")
        first = 2010
    else:
        d = pd.read_csv(
            DATA / ("industry" + key + ".csv.gz"), index_col=0, parse_dates=[0]
        )
        p = (1 + d / 100).cumprod()
        reserve = pd.Series(1.0, index=p.index)
        first = 1940 if key == "30" else 1985
    ix = p.index
    n = p.shape[1]
    s = np.where(ix[:-1].month != ix[1:].month)[0]
    s = s[(s >= 252) & (s + 3 < len(p))]
    assert ix[s[-1] + 1].year == (1972 if key == "30" else 2026)
    e = s + 1
    y = p.values[e[1:]] / p.values[e[:-1]] - 1
    s = s[:-1]
    assert np.all(ix[s + 1].month != ix[s].month)
    d1 = p.pct_change()
    metrics = [p.pct_change(i) for i in (21, 63, 126, 252)] + [
        p.shift(21) / p.shift(252) - 1,
        d1.rolling(21).std(),
        d1.rolling(126).std(),
        p / p.rolling(126).max() - 1,
    ]
    x = np.stack([rankdata(m.values[s], axis=1) / n for m in metrics], axis=-1)
    assert np.isfinite(x).all()
    k = round(n * 0.2)
    pct = rankdata(y, axis=1) / n
    win = (pct > (n - k) / n).astype(float)
    assert (win.sum(axis=1) == k).all()
    price = np.column_stack([p.values, reserve.values])
    a = dict(
        tick=list(p.columns) + ["SHY" if key == "ETF" else "reserve"],
        px=price,
        dates=ix,
        s=s,
        entry=ix[e[:-1]],
        end=ix[e[1:]],
        signal=ix[s],
        y=y,
        x=x,
        k=k,
        rank=pct,
        hit=win,
        first=first,
        yr=ix[e[:-1]].year,
        raw=metrics[2].values[s],
        skip=metrics[4].values[s],
    )
    a["eligible"] = (
        (a["raw"] > reserve.pct_change(126).values[s, None])
        if key == "ETF"
        else np.ones_like(y, dtype=bool)
    )
    return a


def fit():
    ps = {i: panel(i) for i in ["49", "12", "ETF"]}
    a = ps["49"]

    def yearblock(year):
        samples = {
            i: np.where(b["yr"] == year)[0] for i, b in ps.items() if year >= b["first"]
        }
        cutoff = min(ps[i]["signal"][sample[0]] for i, sample in samples.items())
        train = np.where(a["end"] < cutoff)[0][-120:]
        assert len(train) == 120 and a["end"][train[-1]] < cutoff
        rec = dict(
            year=year,
            cutoff=cutoff,
            first_training_signal=a["signal"][train[0]],
            last_label=a["end"][train[-1]],
            months=len(train),
            rows=len(train) * 49,
        )
        frames = []
        ranks = {}
        X = a["x"][train].reshape(-1, 8)
        for target in ["rank", "hit"]:
            y = a[target][train].ravel()
            reg = RandomForestRegressor(
                n_estimators=96,
                max_depth=5,
                min_samples_leaf=80,
                max_features=0.75,
                random_state=71,
                n_jobs=1,
            ).fit(X, y)
            rec[target + "_fit_corr"] = np.corrcoef(y, reg.predict(X))[0, 1]
            for i, test in samples.items():
                v = ps[i]["x"][test].reshape(-1, 8)
                ranks[i, target] = reg.predict(v)
        for i, test in samples.items():
            b = ps[i]
            n = len(b["tick"]) - 1
            frames.append(
                pd.DataFrame(
                    dict(
                        panel=i,
                        signal=np.repeat(b["signal"][test], n),
                        entry=np.repeat(b["entry"][test], n),
                        end=np.repeat(b["end"][test], n),
                        asset=np.tile(b["tick"][:-1], len(test)),
                        eligible=b["eligible"][test].ravel().astype(int),
                        momentum=b["raw"][test].ravel(),
                        skip=b["skip"][test].ravel(),
                        forest=ranks[i, "rank"],
                        classifier=ranks[i, "hit"],
                        realised=b["y"][test].ravel(),
                        win=b["hit"][test].ravel().astype(int),
                    )
                )
            )
        return rec, pd.concat(frames)

    with ThreadPoolExecutor(max_workers=3) as ex:
        result = list(ex.map(yearblock, range(1985, 2026)))
    write("training", [a[0] for a in result])
    write("predictions", pd.concat([a[1] for a in result]), True)
    print("Complete fits", len(result), "years")


if __name__ == "__main__":
    fit()
