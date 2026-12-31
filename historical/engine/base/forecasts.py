"""Annual purged SPY fits. The portfolio receives five returns after the order fills."""

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.signal import lfilter
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from common import read, emit, O


def features(px, v):
    r = np.log(px).diff()
    sq = r * r
    x = pd.DataFrame(index=r.index)
    for n in [5, 10, 21, 63]:
        x[f"rv{n}"] = np.sqrt(252 * sq.rolling(n).mean())
    x["r"] = r
    x["neg"] = r.clip(upper=0).pow(2).rolling(5).mean()
    x["abs"] = r.abs()
    x["mom"] = r.rolling(21).sum()
    x["vix"] = v.shift(1) / 100
    x["dvix"] = v.diff(5).shift(1) / 100
    x["ewma"] = np.sqrt(252 * sq.ewm(alpha=0.06, adjust=False).mean())
    x["one"] = 252 * sq
    x["week"] = x.rv5**2
    x["month"] = x.rv21**2
    x["actual"] = x.rv5.shift(-6)
    x["entry"] = r.index.to_series().shift(-1)
    x["end"] = r.index.to_series().shift(-6)
    scale = x.rv63.clip(lower=1e-8)
    for col in ["rv5", "rv10", "rv21", "abs", "r", "mom", "neg"]:
        x["z_" + col] = x[col] / scale ** (2 if col == "neg" else 1)
    return x


def garch(r, train_n):
    # Zero conditional mean. Gaussian QML in percent returns with learned variance level.
    z = (100 * r) ** 2
    init = z[:train_n].mean()

    def recursive(theta, s):
        long, a, b = theta
        w = long * (1 - a - b)
        return lfilter([1], [1, -b], w + a * s, zi=[b * init])[0]

    def loss(theta):
        h = np.r_[init, recursive(theta, z[: train_n - 1])]
        return np.mean(np.log(h) + z[:train_n] / h)

    fits = [
        minimize(
            loss,
            [init, a, b],
            bounds=[(0.01, 40), (1e-6, 0.5), (0.01, 0.999)],
            constraints={"type": "ineq", "fun": lambda u: 0.9997 - u[1] - u[2]},
            method="SLSQP",
            options={"ftol": 1e-11, "maxiter": 300},
        )
        for a, b in [(0.08, 0.9), (0.15, 0.7)]
    ]
    opt = min([r for r in fits if r.success], key=lambda x: x.fun)
    var, a, b = opt.x
    assert a + b < 1
    h1 = recursive(opt.x, z)
    # h1 is t+1 given t. The five returns to forecast are t+2 through t+6.
    ans = var + (h1 - var) * np.mean((a + b) ** np.arange(1, 6))
    return np.r_[np.nan, np.sqrt(252 * ans) / 100], (var, a, b)


def fit():
    px = read("funds.csv").loc["2013":]
    v = px.pop("^VIX")
    allx = pd.concat(
        {s: features(px[s], v) for s in px}, names=["ticker", "origin"]
    ).reset_index()
    spy = allx[allx.ticker == "SPY"]
    basic = ["rv5", "rv10", "rv21", "rv63", "r", "neg", "abs", "mom"]
    macro = ["vix", "dvix"]
    norm = [s for s in spy if s.startswith("z_")] + macro
    har = ["one", "week", "month"]
    log = []
    chunks = []
    for year in range(2015, 2027):
        cut = pd.Timestamp(year, 1, 1)
        train = spy[spy.end < cut].dropna()
        valid = allx[(allx.origin.dt.year == year) & allx.end.notna()].copy()
        assert train.end.max() < cut <= valid.origin.min()
        tr = train.actual
        har_model = LinearRegression().fit(train[har].values, tr.values**2)
        valid["HAR"] = np.sqrt(np.maximum(har_model.predict(valid[har].values), 1e-10))
        for lab, cols in [("plain", basic), ("VIX", basic + macro), ("scaled", norm)]:
            rf = RandomForestRegressor(
                n_estimators=160,
                max_features="sqrt",
                min_samples_leaf=25,
                max_depth=9,
                random_state=47,
                n_jobs=1,
            )
            if lab == "scaled":
                u = (tr / train.rv63).values
                # Both moments use exactly the same leaf weights. Rescale each response for splitting.
                y = np.column_stack((u, u * u))
                sc = y.std(axis=0)
                rf.fit(train[cols].values, y / sc)
                mu, m2 = (rf.predict(valid[cols].values) * sc).T
                valid[lab] = mu * valid.rv63
                valid["second"] = m2 * valid.rv63**2
                assert (valid.second + 1e-12 >= valid.scaled**2).all()
            else:
                rf.fit(train[cols].values, tr.values)
                valid[lab] = rf.predict(valid[cols].values)
        r = np.log(px.SPY).diff().dropna()
        pred, params = garch(r.to_numpy(), int((r.index < cut).sum()))
        valid["GARCH"] = np.nan
        on = valid.ticker.eq("SPY")
        valid.loc[on, "GARCH"] = (
            pd.Series(pred, index=px.index).reindex(valid.loc[on, "origin"]).values
        )
        log.append(
            [
                year,
                train.origin.min(),
                train.origin.max(),
                train.end.max(),
                len(train),
                valid.origin.min(),
                r.index[r.index < cut].max(),
                *params,
            ]
        )
        chunks.append(
            valid[
                [
                    "origin",
                    "entry",
                    "end",
                    "ticker",
                    "actual",
                    "vix",
                    "rv21",
                    "ewma",
                    "HAR",
                    "GARCH",
                    "plain",
                    "VIX",
                    "scaled",
                    "second",
                ]
            ]
        )
        print("SPY", year, len(train), "mature labels", flush=True)
    emit(
        "vol_fits",
        pd.DataFrame(
            log,
            columns=[
                "year",
                "first",
                "last",
                "last_label",
                "n",
                "first_forecast",
                "last_garch_input",
                "long_var",
                "alpha",
                "beta",
            ],
        ),
    )
    full = pd.concat(chunks).sort_values(["origin", "ticker"]).reset_index(drop=True)
    full.to_csv(
        O / "forecasts.csv.gz",
        index=False,
        float_format="%.12g",
        compression={"method": "gzip", "mtime": 0},
    )


if __name__ == "__main__":
    fit()
