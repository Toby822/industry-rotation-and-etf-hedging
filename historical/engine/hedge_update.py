"""Reprice the same delayed put decisions with an opening update and separate intraday sample."""

from statlib import BASE, ROOT, DATA, OUT, write, boot, ci
import sys, os
import numpy as np, pandas as pd

sys.path.insert(0, str(BASE))
import hedges

EARLY = pd.to_datetime(
    "2015-11-27 2015-12-24 2016-11-25 2017-07-03 2017-11-24 2018-07-03 2018-11-23 2018-12-24 2019-07-03 2019-11-29 2019-12-24 2020-11-27 2020-12-24 2021-11-26 2022-11-25 2023-07-03 2023-11-24".split()
)


def get_raw(name, forecasts):
    prev = Path.cwd()
    try:
        os.chdir(BASE)
        a, _ = hedges.panel(name, forecasts)
    finally:
        os.chdir(prev)
    bars = pd.read_csv(DATA / (name + ".csv"), parse_dates=["dt"])
    assert bars.dt.is_unique
    bars["short_day"] = bars.dt.isin(EARLY)
    if name != "IWM":
        bars["late_ok"] = (
            (~bars.short_day)
            & (bars.late_size > 0)
            & (bars.opening_size > 0)
            & (bars["first"] > 0)
            & (bars.late > 0)
        )
    a = a.merge(bars, on="dt", how="left", validate="many_to_one")
    assert np.allclose(a.close, a.spot)
    a["phase"] = (
        a.start_k - int(bars.index[bars.dt == pd.Timestamp("2020-01-02")][0])
    ) % 5
    return a


from pathlib import Path


def market(a, col):
    return a[col].to_numpy().reshape(-1, 7)


def gamma_stock(delta, gamma, previous, now, ex):
    # Apply the previous local slope to a known move in the unadjusted ETF.
    return np.rint(100 * np.clip(-delta - gamma * (now + ex - previous), 0.0, 1.0))


def band(x):
    x = x.copy()
    for j in range(1, x.shape[1]):
        x[:, j] = np.where(abs(x[:, j] - x[:, j - 1]) < 5, x[:, j - 1], x[:, j])
    return x


def trace(a, units, fees, morning=None, trade_price=None):
    # units have five columns. Each is the stock position after the corresponding closing trade.
    m = lambda k: market(a, k)
    stock = m("spot")[:, 1:]
    rate = m("fund")[:, :5]
    div = m("div_amt")[:, 2:]
    mid = m("mid")
    buy = m("ask")[:, 1]
    sell = m("bid")[:, 6]
    q = units[:, 0]
    fee = q * stock[:, 0] * fees / 1e4
    cash = -100 * buy - 0.65 - q * stock[:, 0] - fee
    pnl = np.zeros_like(cash)
    fin = pnl.copy()
    income = pnl.copy()
    turn = pnl.copy()
    allshares = q.copy()
    for j in range(5):
        fi = cash * rate[:, j]
        inc = q * div[:, j]
        cash += fi + inc
        fin += fi
        income += inc
        if morning is not None:
            w = morning[:, j]
            pr = trade_price[:, j]
            change = w - q
            pnl += q * (pr - stock[:, j]) + w * (stock[:, j + 1] - pr)
            f = abs(change) * pr * fees / 1e4
            cash -= change * pr + f
            fee += f
            allshares += abs(change)
            turn += abs(change)
            q = w
        else:
            pnl += q * (stock[:, j + 1] - stock[:, j])
        change = (units[:, j + 1] if j != 4 else 0) - q
        f = abs(change) * stock[:, j + 1] * fees / 1e4
        cash -= change * stock[:, j + 1] + f
        fee += f
        allshares += abs(change)
        if j != 4:
            turn += abs(change)
        q = q + change
    cash += 100 * sell - 0.65
    om = 100 * (mid[:, 6] - mid[:, 1])
    spread = 100 * (buy - mid[:, 1] + mid[:, 6] - sell)
    assert np.allclose(
        cash, om + pnl + income + fin - spread - fee - 1.30, rtol=0, atol=1e-7
    )
    assert np.all(q == 0)
    z = a.iloc[::7][
        ["ticker", "origin", "entry_day", "end", "cid", "strike", "phase", "yr"]
    ].reset_index(drop=True)
    z["underlying"] = stock[:, 0]
    z["put_ask"] = buy
    z["put_bid"] = sell
    for key, v in dict(
        option_mid=om,
        spread=spread,
        option_fees=1.30,
        stock=pnl,
        stock_fees=fee,
        dividends=income,
        interest=fin,
        pnl=cash,
        net_bp=cash / stock[:, 0] * 100,
        rebalance=turn,
        shares=allshares,
    ).items():
        z[key] = v
    for j in range(5):
        z[f"close{j+1}"] = units[:, j]
        if morning is not None:
            z[f"am{j+1}"] = morning[:, j]
    return z


def score(g):
    x = g.net_bp.to_numpy()
    return dict(
        n=len(g),
        rmse=np.sqrt((x * x).mean()),
        mean_bp=x.mean(),
        mean_usd=g.pnl.mean(),
        worst5=np.sort(x)[: int(np.ceil(len(g) * 0.05))].mean(),
        rebalanced=g.rebalance.mean(),
        allshares=g.shares.mean(),
        mean_stock_cost=g.stock_fees.mean(),
    )


def main():
    forecasts = pd.read_csv(BASE / "results/forecasts.csv.gz", parse_dates=["origin"])
    orig = pd.read_csv(BASE / "results/hedge_trades.csv.gz", parse_dates=["origin"])
    stats = []
    logs = []
    intra = []
    mchecks = []
    legs = []
    for name in ["SPY", "QQQ", "IWM"]:
        full = get_raw(name, forecasts)
        full["entry_day"] = full.start_k.map(
            full[full.age == 1].set_index("start_k").dt
        )
        a = full[full.yr >= 2020]
        m = lambda k: market(a, k)
        d = m("delta")[:, :5]
        gamma = m("gamma")[:, :5]
        prev = m("spot")[:, :5]
        op = m("open")[:, 1:6]
        ex = m("div_amt")[:, 1:6]
        lag = np.rint(-100 * d)
        gap = gamma_stock(d, gamma, prev, op, ex)
        policies = {
            "delta": lag,
            "band": band(lag),
            "open": gap,
            "open_band": band(gap),
        }
        for policy in ["chain_rf", "risk_rf", "constant"]:
            ref = orig[(orig.ticker == name) & (orig.model == policy)]
            assert np.array_equal(ref.origin.to_numpy(), m("origin")[:, 0])
            policies[policy] = ref[[f"shares{j}" for j in range(1, 6)]].to_numpy(float)
        for policy, units in policies.items():
            for fee in [0, 1, 5]:
                z = trace(a, units, fee)
                z["model"] = policy
                if fee == 1:
                    logs.append(z)
                    if policy not in ["open", "open_band"]:
                        ref = orig[
                            (orig.ticker == name)
                            & (
                                orig.model
                                == ("delta_band" if policy == "band" else policy)
                            )
                        ]
                        assert np.allclose(z.net_bp, ref.net_bp, rtol=1e-8, atol=1e-6)
                for phase in [-1, 0, 1, 2, 3, 4]:
                    v = z if phase == -1 else z[z.phase == phase]
                    if phase != -1:
                        assert np.all(
                            v.entry_day.to_numpy()[1:] >= v.end.to_numpy()[:-1]
                        )
                    stats.append(
                        dict(
                            ticker=name, phase=phase, fee=fee, model=policy, **score(v)
                        )
                    )
        detail = a[a.age < 5][
            ["ticker", "cid", "origin", "dt", "age", "delta", "gamma", "spot", "phase"]
        ].copy()
        detail["open"] = op.ravel()
        detail["ex"] = ex.ravel()
        detail["order_date"] = m("dt")[:, 1:6].ravel()
        detail["fill"] = m("spot")[:, 1:6].ravel()
        detail["lagged_shares"] = lag.ravel()
        detail["updated_shares"] = gap.ravel()
        legs.append(detail)
        if name == "IWM":
            continue
        a = full
        daily = pd.read_csv(DATA / (name + ".csv"))
        # Use intraday relatives to undo a level adjustment. The scaling factor uses the opening bar only.
        scale = m("open") / m("first")
        for key in ["late", "morning", "next_trade"]:
            a.loc[:, "u_" + key] = (m(key) * scale).ravel()
        err = abs(m("last") / m("first") - m("close") / m("open")) * 1e4
        quality = (
            (m("bars") == 390)
            & m("late_ok")
            & (m("morning_size") > 0)
            & (m("last_size") > 0)
            & (m("size") > 0)
            & np.isfinite(m("u_morning") + m("u_next_trade") + m("u_late"))
        )
        valid = quality[:, 1:].all(1) & np.isfinite(
            m("gamma")[:, :6] + m("delta")[:, :6]
        ).all(1)
        errmax = np.where(valid, np.max(err[:, 1:], axis=1), np.nan)
        mchecks.append(
            pd.DataFrame(
                dict(
                    ticker=name,
                    origin=m("origin")[:, 0],
                    valid=valid.astype(int),
                    max_gap_bp=errmax,
                )
            )
        )
        a = full.iloc[np.repeat(valid, 7)].copy()

        def hedge_at(col, offset):
            sl = slice(offset, 5 + offset)
            fu = slice(1 + offset, 6 + offset)
            return gamma_stock(
                m("delta")[:, sl],
                m("gamma")[:, sl],
                m("spot")[:, sl],
                m(col)[:, fu],
                m("div_amt")[:, fu],
            )

        qlag = np.rint(-100 * m("delta")[:, :5])
        qopen = hedge_at("open", 0)
        qlate = hedge_at("u_late", 0)
        qearly = hedge_at("u_morning", 1)
        fills = m("u_next_trade")[:, 2:7]
        for policy, q in [
            ("delta", qlag),
            ("open", qopen),
            ("late", qlate),
            ("twice", qlate),
        ]:
            z = trace(a, q, 1, qearly if policy == "twice" else None, fills)
            z["model"] = policy
            z["max_bar_gap"] = errmax[valid]
            intra.append(z)
    tape = write("hedge_paths", pd.concat(logs), True)
    write("hedge_decisions", pd.concat(legs), True)
    write("hedge_summary", stats)
    write("bar_coverage", pd.concat(mchecks))
    it = write("intraday_paths", pd.concat(intra), True)
    rows = []
    for label, g in it.groupby(["ticker", "model", it.yr >= 2020]):
        for tag, mask in [
            ("complete", g.yr > 0),
            ("within10bp", g.max_bar_gap <= 10),
            ("within30bp", g.max_bar_gap <= 30),
        ]:
            v = g[mask]
            rows.append(
                dict(
                    ticker=label[0],
                    model=label[1],
                    period="test" if label[2] else "prior",
                    quality=tag,
                    first=v.origin.min(),
                    last=v.end.max(),
                    **score(v),
                )
            )
    write("intraday_summary", rows)
    pairs = []
    stress = []
    for label, g in list(tape.groupby("ticker")) + [("pooled", tape)]:
        for phase in [0, -1]:
            v = g if phase == -1 else g[g.phase == phase]
            for m1, m0 in [
                ("open", "delta"),
                ("open_band", "open"),
                ("open", "chain_rf"),
                ("open", "constant"),
                ("band", "delta"),
            ]:
                l = v[v.model == m1]
                r = v[v.model == m0]
                assert (
                    l[["ticker", "origin"]]
                    .reset_index(drop=True)
                    .equals(r[["ticker", "origin"]].reset_index(drop=True))
                )
                for year in [0, 2020, 2021, 2022, 2023, 2024, 2025]:
                    err = lambda t: np.sqrt((t.loc[t.yr != year, "net_bp"] ** 2).mean())
                    stress.append(
                        dict(
                            ticker=label,
                            phase=phase,
                            model=m1,
                            base=m0,
                            omit=year,
                            rmse_change=err(l) - err(r),
                        )
                    )
                z = (
                    pd.DataFrame(
                        dict(
                            day=l.origin.to_numpy(),
                            count=1,
                            l2=l.net_bp.to_numpy() ** 2,
                            r2=r.net_bp.to_numpy() ** 2,
                            trade=l.rebalance.to_numpy() - r.rebalance.to_numpy(),
                            pnl=l.net_bp.to_numpy() - r.net_bp.to_numpy(),
                        )
                    )
                    .groupby("day")
                    .sum()
                    .to_numpy()
                )
                for length in ([2, 4, 12] if phase == 0 else [10, 21, 63]):
                    draws = boot(z, length)

                    def transform(t):
                        n = t[..., 0]
                        return np.stack(
                            [
                                np.sqrt(t[..., 1] / n) - np.sqrt(t[..., 2] / n),
                                t[..., 3] / n,
                                t[..., 4] / n,
                            ],
                            axis=-1,
                        )

                    dif = transform(z.mean(0))
                    b = transform(draws)
                    for j, k in enumerate(["rmse", "turnover", "mean"]):
                        pairs.append(
                            dict(
                                ticker=label,
                                phase=phase,
                                model=m1,
                                base=m0,
                                measure=k,
                                block=length,
                                n=len(l),
                                change=dif[j],
                                **ci(b[:, j]),
                            )
                        )
    write("hedge_intervals", pairs)
    write("hedge_stress", stress)


if __name__ == "__main__":
    main()
