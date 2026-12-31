"""Audit minute data availability without conditioning the closing order on later stock bars."""

import pandas as pd, numpy as np
from statlib import BASE, DATA, OUT, write, boot, ci
from hedge_update import get_raw, market, gamma_stock, trace, score, band, hedges
from sklearn.ensemble import RandomForestRegressor


def main():
    fc = pd.read_csv(BASE / "results/forecasts.csv.gz", parse_dates=["origin"])
    s = []
    pair = []
    orders = []
    legs = []
    counts = []
    matched = pd.read_csv(OUT / "bar_coverage.csv", parse_dates=["origin"])
    fields = hedges.OPT + ["move_frac", "gamma_move", "fresh"]

    def augment(a):
        a = a.copy()
        a["px_late"] = a.late * a.open / a["first"]
        a["next_px"] = a.groupby("start_k").px_late.shift(-1)
        a["move"] = a.next_px + a.groupby("start_k").div_amt.shift(-1) - a.spot
        a["move_frac"] = a.move / a.spot
        a["gamma_move"] = a.gamma * a.move
        a["fresh"] = (a.delta + a.gamma_move).clip(-1, 0)
        return a[a.age < 5]

    pre = get_raw("SPY", fc)
    pre = augment(
        pre[
            pre.origin.isin(
                matched.loc[(matched.ticker == "SPY") & (matched.valid == 1), "origin"]
            )
        ]
    )
    tr = pre[(pre.end < "2020-01-01") & (pre.x.abs() > 1e-8)]
    assert tr.origin.nunique() == 1171 and len(tr) == 5855
    forest = RandomForestRegressor(
        n_estimators=144,
        max_features=0.8,
        min_samples_leaf=100,
        max_depth=5,
        n_jobs=1,
        random_state=113,
    )
    forest.fit(
        tr[fields],
        tr.fresh - tr.y / tr.x,
        sample_weight=tr.x**2 / tr.groupby("dt").x.transform("size"),
    )
    for name, stop in [("SPY", "2021-05-06"), ("QQQ", "2024-01-10")]:
        a = get_raw(name, fc)
        a = a[(a.yr >= 2020) & (a.end <= stop)].copy()
        a["entry_day"] = a.start_k.map(a[a.age == 1].set_index("start_k").dt)
        m = lambda k: market(a, k)
        # All stock inputs to the position are known before the order. No final close, closing size or full day count is used.
        move = m("late")[:, 1:6] * m("open")[:, 1:6] / m("first")[:, 1:6]
        valid = m("late_ok")[:, 1:6]
        d = m("delta")[:, :5]
        stale = np.rint(-100 * d)
        fresh = gamma_stock(
            d, m("gamma")[:, :5], m("spot")[:, :5], move, m("div_amt")[:, 1:6]
        )
        held = np.where(valid, fresh, stale)
        fresh_training_clock = augment(a)
        available = fresh_training_clock.loc[valid.ravel()]
        correction = forest.predict(available[fields])
        forest_shares = stale.copy()
        forest_shares[valid] = np.rint(
            100 * np.clip(-available.fresh.to_numpy() + correction, 0, 1)
        )
        record = a[a.age < 5][
            ["ticker", "cid", "origin", "phase", "dt", "delta", "gamma", "spot"]
        ].copy()
        record["trade_day"] = m("dt")[:, 1:6].ravel()
        record["observed"] = valid.ravel().astype(int)
        record["late_price"] = np.where(valid, move, np.nan).ravel()
        record["shares"] = held.astype(int).ravel()
        record["fill_price"] = m("spot")[:, 1:6].ravel()
        record["short_day"] = m("short_day")[:, 1:6].ravel().astype(int)
        record["ex"] = m("div_amt")[:, 1:6].ravel()
        record["lagged"] = stale.astype(int).ravel()
        record["forest_shares"] = forest_shares.ravel()
        assert (record.observed * record.short_day == 0).all() and np.isfinite(
            held
        ).all()
        legs.append(record)
        for tag, q in [
            ("delta", stale),
            ("update", held),
            ("limit", band(held)),
            ("forest", forest_shares),
        ]:
            for bp in [0, 1, 5]:
                g = trace(a, q, bp)
                g["model"] = tag
                if bp == 1:
                    orders.append(g)
                for phase in [-1, 0, 1, 2, 3, 4]:
                    mask = g.phase == phase if phase != -1 else np.ones(len(g), bool)
                    s.append(
                        dict(
                            ticker=name,
                            model=tag,
                            bp=bp,
                            phase=phase,
                            missed_updates=int((~valid[mask]).sum()),
                            **score(g[mask])
                        )
                    )
        bars = pd.read_csv(DATA / (name + ".csv"))
        bars = bars[bars.dt.between("2020-01-02", stop)]
        validation = (bars["last"] / bars["first"] - bars.close / bars.open).abs() * 1e4
        counts.append(
            dict(
                ticker=name,
                first=a.origin.min(),
                end=stop,
                signal_count=len(held),
                stock_decisions=held.size,
                replacements=(~valid).sum(),
                unique_replacement_dates=record.loc[
                    record.observed == 0, "trade_day"
                ].nunique(),
                median_discrepancy_bp=validation.median(),
                p99_discrepancy_bp=validation.quantile(0.99),
            )
        )
    paths = write("available_paths", pd.concat(orders), True)
    write("available_decisions", pd.concat(legs), True)
    write("availability", counts)
    write("available_summary", s)
    for name, g in paths.groupby("ticker"):
        for phase in [0, -1]:
            d = g[g.phase == phase] if phase == 0 else g
            for label, ref in [
                ("update", "delta"),
                ("limit", "update"),
                ("forest", "update"),
            ]:
                a = d[d.model == label].set_index("origin")
                b = d[d.model == ref].set_index("origin")
                assert a.index.equals(b.index)
                v = np.column_stack(
                    [
                        a.net_bp**2,
                        b.net_bp**2,
                        a.rebalance - b.rebalance,
                        a.net_bp - b.net_bp,
                    ]
                )
                for length in ([2, 4, 12] if phase == 0 else [10, 21, 63]):
                    dist = boot(v, length)

                    def compare(x):
                        return [
                            np.sqrt(x[..., 0]) - np.sqrt(x[..., 1]),
                            x[..., 2],
                            x[..., 3],
                        ]

                    for tag, c, r in zip(
                        ["rmse", "shares", "mean"], compare(v.mean(0)), compare(dist)
                    ):
                        pair.append(
                            dict(
                                ticker=name,
                                phase=phase,
                                model=label,
                                base=ref,
                                block=length,
                                measure=tag,
                                change=c,
                                **ci(r)
                            )
                        )
    write("available_intervals", pair)


if __name__ == "__main__":
    main()
