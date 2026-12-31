"""One long ETF put per episode, with a one session order delay, real spreads and integer stock hedges."""

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from common import O, emit, read
from timing import interval

OPT = ["delta", "gamma_scaled", "vega_scaled", "iv", "log_m", "days", "spread"]
FORE = OPT + ["risk", "uncertainty", "risk_to_iv", "vix"]
POLICIES = [
    "put_only",
    "frozen_delta",
    "delta",
    "constant",
    "chain_rf",
    "risk_rf",
    "delta_band",
    "risk_band",
]
NAMES = ["SPY", "QQQ", "IWM"]


def panel(name, forecast):
    s = pd.read_csv("inputs/" + name.lower() + "_spot.csv", parse_dates=["dt"])
    opt = pd.read_csv("inputs/" + name.lower() + "_puts.csv.gz", parse_dates=["expiry"])
    if name == "IWM":
        assert s.div_amt.isna().all()
        official = pd.read_csv(
            "inputs/iwm_distributions.csv", parse_dates=[0], index_col=0
        ).totalDistribution
        assert len(official) == 23 and official.index.isin(s.dt).all()
        s["div_amt"] = s.dt.map(official).fillna(0.0)
    prices = read("funds.csv")[name].reindex(s.dt)
    diff = (
        prices.pct_change().values - ((s.spot + s.div_amt) / s.spot.shift() - 1)
    ).abs()
    assert diff.max() < 0.003, (name, diff.max())
    rates = (
        pd.read_csv("inputs/rates.csv", parse_dates=[0], index_col=0)
        .iloc[:, 0]
        .ffill()
        .shift(1)
    )
    s["ir"] = rates.reindex(s.dt).values / 100
    v = forecast[forecast.ticker == name].set_index("origin").reindex(s.dt)
    assert v.scaled.notna().all()
    s["risk"] = v.scaled.values
    s["uncertainty"] = np.sqrt(np.maximum(0.0, v.second.values - v.scaled.values**2))
    s["vix"] = v.vix.values
    assert not s[["ir", "risk", "uncertainty", "vix"]].isna().any().any()
    opt["k"] = opt.start_k + opt.age
    opt = opt.merge(s, on="k", how="left", validate="many_to_one")
    # All origins are accounted for including those without an eligible contract.
    counts = []
    selected = set(opt.start_k.unique())
    reason = {}
    for k in range(len(s)):
        if k + 6 >= len(s):
            reason[k] = "unfinished"
        elif k not in selected:
            reason[k] = "no eligible contract"
        elif s.dt[k].year < 2020 <= s.dt[k + 6].year:
            reason[k] = "straddles first test"
        else:
            reason[k] = "candidate"
    invalid = (
        opt.bid.isna()
        | (opt.ask < opt.bid)
        | (opt.bid < 0)
        | (opt.ask <= 0)
        | ((opt.age == 1) & (opt.ask_size < 1))
        | ((opt.age == 6) & (opt.bid_size < 1))
        | (
            (opt.age < 5)
            & (
                ~opt.delta.between(-1, 0)
                | opt.iv.isna()
                | opt.vega.isna()
                | opt.gamma.isna()
            )
        )
    )
    for k in opt.loc[invalid, "start_k"].unique():
        if reason[k] == "candidate":
            reason[k] = "invalid or missing quote"
    for k in reason:
        if reason[k] == "candidate":
            reason[k] = "test" if s.dt[k].year >= 2020 else "training"
        counts.append(dict(ticker=name, origin=s.dt[k], reason=reason[k]))
    a = opt[opt.start_k.map(reason).isin(["training", "test"])].copy()
    assert len(a) % 7 == 0 and a.groupby("start_k").size().eq(7).all()
    a["mid"] = (a.bid + a.ask) * 0.5
    a["days"] = (a.expiry - a.dt).dt.days
    a["spread"] = (a.ask - a.bid) / a.mid.clip(lower=0.01)
    a["gamma_scaled"] = a.gamma * a.spot
    a["vega_scaled"] = a.vega / a.spot
    a["log_m"] = np.log(a.strike / a.spot)
    a["risk_to_iv"] = a.risk / a.iv.clip(lower=0.01)
    a["origin"] = a.start_k.map(s.dt)
    a["ticker"] = name
    a["end"] = (a.start_k + 6).map(s.dt)
    a["yr"] = a.origin.dt.year
    # A feature on day i sets shares held from the close i+1 to i+2.
    step = (a.dt.shift(-2) - a.dt.shift(-1)).dt.days
    a["fund"] = a.ir.shift(-1) * step / 365
    a["x"] = (
        a.spot.shift(-2) + a.div_amt.shift(-2) - a.spot.shift(-1) * (1 + a.fund)
    ) / a.spot.shift(-1)
    a["y"] = (a.mid.shift(-2) - a.mid.shift(-1) * (1 + a.fund)) / a.spot.shift(-1)
    # Remove cross-episode forward values for the two nondecision rows.
    a.loc[a.age >= 5, ["x", "y", "fund"]] = np.nan
    return a, counts


def decision_data(a):
    h = a[a.age < 5].copy()
    assert h[FORE + ["x", "y", "fund"]].notna().all().all()
    assert (h.dt < h.end).all()
    return h


def fit(day):
    # Minimise sample squared hedging error directly. Dividing by x is stable after weighting by x squared.
    test = day[day.yr >= 2020].copy()
    test["put_only"] = 0.0
    test["delta"] = -test.delta_source
    test["frozen_delta"] = test.groupby(["ticker", "start_k"]).delta.transform("first")
    log = []
    for yr in range(2020, 2026):
        cutoff = pd.Timestamp(yr, 1, 1)
        tr = day[
            (day.ticker == "SPY") & (day.end < cutoff) & (day.x.abs() > 1e-8)
        ].copy()
        val = test.yr.eq(yr)
        assert tr.end.max() < cutoff <= test.loc[val, "origin"].min()
        # Equal weight each decision date before estimating conditional residual slope.
        target = -(tr.y / tr.x - tr.delta_source)
        w = tr.x**2 / tr.groupby("dt").x.transform("size")
        c = np.average(target, weights=w)
        test.loc[val, "constant"] = test.loc[val, "delta"] + c
        for lab, cols in [("chain_rf", OPT), ("risk_rf", FORE)]:
            X = ["delta_source" if var == "delta" else var for var in cols]
            mdl = RandomForestRegressor(
                n_estimators=144,
                max_features=0.8,
                min_samples_leaf=100,
                max_depth=5,
                n_jobs=1,
                random_state=113,
            )
            mdl.fit(tr[X], target, sample_weight=w)
            test.loc[val, lab] = test.loc[val, "delta"] + mdl.predict(test.loc[val, X])
        log.append(
            dict(
                year=yr,
                n_train_steps=len(tr),
                train_dates=tr.dt.nunique(),
                train_episodes=tr.origin.nunique(),
                last_end=tr.end.max(),
                first_signal=test.loc[val, "origin"].min(),
                constant_adjustment=c,
            )
        )
    emit("hedge_fits", log)
    return test


def shares(h, policy):
    key = {"delta_band": "delta", "risk_band": "risk_rf"}.get(policy, policy)
    goal = np.rint(100 * np.clip(h[key].to_numpy().reshape(-1, 5), 0, 1))
    if policy.endswith("band"):
        for j in range(1, 5):
            keep = np.abs(goal[:, j] - goal[:, j - 1]) < 5
            goal[keep, j] = goal[keep, j - 1]
    return goal


def paths(option, decisions, policy, stockbp=1.0, spread=1.0):
    # A zero initial equity cash account finances the option and shares. Mark all legs to cash at exit.
    a = option

    def mat(column):
        return a[column].to_numpy().reshape(-1, 7)

    units = shares(decisions, policy)
    stock = mat("spot")[:, 1:]
    div = mat("div_amt")[:, 2:]
    mid = mat("mid")
    bid = mat("bid")
    ask = mat("ask")
    rate = decisions.fund.values.reshape(-1, 5)
    entry = mid[:, 1] + spread * (ask[:, 1] - mid[:, 1])
    exitprice = mid[:, 6] - spread * (mid[:, 6] - bid[:, 6])
    trade = np.diff(
        units,
        axis=1,
        prepend=np.zeros((len(units), 1)),
        append=np.zeros((len(units), 1)),
    )
    fee = np.abs(trade) * stock * stockbp / 1e4
    cash = -100 * entry - 0.65 - trade[:, 0] * stock[:, 0] - fee[:, 0]
    financing = np.zeros_like(cash)
    for j in range(5):
        interest = cash * rate[:, j]
        financing += interest
        cash = (
            cash
            + interest
            + div[:, j] * units[:, j]
            - trade[:, j + 1] * stock[:, j + 1]
            - fee[:, j + 1]
        )
    cash = cash + 100 * exitprice - 0.65
    opt_move = (mid[:, 6] - mid[:, 1]) * 100
    crossing = ((entry - mid[:, 1]) + (mid[:, 6] - exitprice)) * 100
    pnl_spot = np.sum(units * np.diff(stock, axis=1), axis=1)
    distrib = (units * div).sum(axis=1)
    recon = (
        opt_move + pnl_spot + distrib + financing - crossing - fee.sum(axis=1) - 1.30
    )
    assert np.allclose(cash, recon, atol=1e-7)
    result = a.iloc[::7][
        ["ticker", "origin", "cid", "strike", "expiry", "end", "yr", "start_k"]
    ].reset_index(drop=True)
    result["schedule"] = result.start_k % 5
    result["entry"] = mat("dt")[:, 1]
    result["model"] = policy
    result["stock_fee_bp"] = stockbp
    result["spread_fraction"] = spread
    result["option_entry"] = entry
    result["option_exit"] = exitprice
    result["stock_entry"] = stock[:, 0]
    result["option_mid_usd"] = opt_move
    result["stock_usd"] = pnl_spot
    result["dividends_usd"] = distrib
    result["funding_usd"] = financing
    result["spread_usd"] = crossing
    result["stock_cost_usd"] = fee.sum(axis=1)
    result["option_fees_usd"] = 1.30
    result["net_usd"] = cash
    result["net_bp"] = cash / (100 * stock[:, 0]) * 1e4
    result["rebalance_shares"] = np.abs(trade[:, 1:-1]).sum(axis=1)
    result["all_shares"] = np.abs(trade).sum(axis=1)
    result["stock_turnover_pct"] = (np.abs(trade) * stock).sum(axis=1) / stock[:, 0]
    result["risk_at_signal"] = mat("risk")[:, 0]
    result["delta_at_signal"] = mat("delta_source")[:, 0]
    result["iv_at_signal"] = mat("iv")[:, 0]
    for j in range(5):
        result["shares" + str(j + 1)] = units[:, j]
        result["spot" + str(j + 1)] = stock[:, j]
    result["spot6"] = stock[:, 5]
    return result


def score(g):
    v = g.net_bp.to_numpy()
    return dict(
        n=len(v),
        mean_net_bp=v.mean(),
        mean_net_usd=g.net_usd.mean(),
        rmse_bp=np.mean(v * v) ** 0.5,
        sd_bp=np.std(v, ddof=1),
        mae_bp=np.mean(abs(v)),
        lower_tail_bp=np.sort(v)[: int(np.ceil(0.05 * len(v)))].mean(),
        mean_rebalance=g.rebalance_shares.mean(),
        mean_shares=g.all_shares.mean(),
        mean_carry_usd=g.funding_usd.mean(),
        mean_spread_usd=g.spread_usd.mean(),
        mean_stock_cost_usd=g.stock_cost_usd.mean(),
    )


def run():
    f = pd.read_csv(O / "forecasts.csv.gz", parse_dates=["origin"])
    frames = []
    removed = []
    for name in NAMES:
        paneldata, count = panel(name, f)
        frames.append(paneldata)
        removed += count
    emit("hedge_origins", removed)
    raw = pd.concat(frames, ignore_index=True)
    d = decision_data(raw).rename(columns={"delta": "delta_source"})
    allrows = raw.rename(columns={"delta": "delta_source"})
    pred = fit(d)
    a = allrows[allrows.yr >= 2020].copy()
    assert np.array_equal(a.iloc[::7].cid.values, pred.iloc[::5].cid.values)
    scores = []
    tapes = []
    windows = []
    stats = []
    for model in POLICIES:
        for bp, spread in [(1.0, 1.0), (0.0, 1.0), (5.0, 1.0), (1.0, 0.0)]:
            trades = paths(a, pred, model, bp, spread)
            for name, g in trades.groupby("ticker"):
                scores.append(
                    dict(
                        model=model, ticker=name, stock_bp=bp, spread=spread, **score(g)
                    )
                )
                if bp == 1 and spread == 1:
                    for key in ["yr", "schedule"]:
                        for level, sub in g.groupby(key):
                            windows.append(
                                dict(
                                    ticker=name,
                                    model=model,
                                    split=key,
                                    level=level,
                                    **score(sub)
                                )
                            )
            if bp == 1 and spread == 1:
                tapes.append(trades)
    trades = pd.concat(tapes, ignore_index=True)
    trades.to_csv(
        O / "hedge_trades.csv.gz",
        index=False,
        float_format="%.11g",
        compression={"method": "gzip", "mtime": 0},
    )
    emit("hedge_scores", scores)
    emit("hedge_windows", windows)
    for name, g in trades.groupby("ticker"):
        p = g.pivot(index="origin", columns="model", values="net_bp")
        turn = g.pivot(index="origin", columns="model", values="rebalance_shares")
        for m, b in [
            ("risk_rf", "delta"),
            ("risk_rf", "chain_rf"),
            ("risk_rf", "constant"),
            ("chain_rf", "delta"),
            ("risk_band", "risk_rf"),
            ("delta_band", "delta"),
            ("delta", "frozen_delta"),
        ]:
            for block in [10, 21, 63]:
                vals = interval(
                    np.column_stack(
                        (p[m] ** 2 - p[b] ** 2, p[m] - p[b], turn[m] - turn[b])
                    ),
                    block,
                )
                for label, (mean, l, h) in zip(
                    ["net_mse_bp2", "mean_bp", "rebalance_shares"], vals, strict=True
                ):
                    stats.append(
                        dict(
                            ticker=name,
                            one=m,
                            base=b,
                            block=block,
                            measure=label,
                            difference=mean,
                            lo=l,
                            hi=h,
                        )
                    )
    emit("hedge_pairs", stats)


if __name__ == "__main__":
    run()
