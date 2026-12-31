"""Compute realised weights, months, paired inference and the switch counterfactual."""

import numpy as np, pandas as pd
from scipy.stats import rankdata
from statlib import OUT, write, boot, ci, cost
from models import panel


def targets(scores, eligible, k, keep):
    n = scores.shape[1]
    goal = np.zeros((len(scores), n + 1))
    live = []
    for j, score in enumerate(scores):
        order = np.argsort(-score, kind="stable")
        live = [i for i in order[:keep] if i in live and eligible[j, i]]
        for i in order:
            if len(live) == k:
                break
            if eligible[j, i] and i not in live:
                live.append(i)
        goal[j, live] = 1 / k
        goal[j, -1] = 1 - len(live) / k
    assert np.allclose(goal.sum(axis=1), 1)
    return goal


def follow(goals, growth, fraction):
    t = np.zeros_like(goals)
    w = np.zeros(t.shape[1])
    for j, (g, r) in enumerate(zip(goals, growth)):
        t[j] = g if j == 0 else fraction * g + (1 - fraction) * w
        w = t[j] * r
        w /= w.sum()
    return t


def prior(t, growth):
    w = t * growth
    w /= w.sum(axis=1, keepdims=True)
    return np.vstack([np.zeros(t.shape[1]), w[:-1]])


def partial_fit():
    b = panel("49")
    t = (b["yr"] >= 1975) & (b["end"] < b["signal"][b["yr"] == 1985][0])
    orders = [targets(b["raw"][t], b["eligible"][t], 10, k) for k in (10, 14)]
    growth = np.column_stack([b["y"][t] + 1, np.ones(t.sum())])

    def rate(a):
        return abs(a - prior(a, growth)).sum(1)[1:].mean()

    lo, hi = 0, 1
    for _ in range(38):
        mid = (lo + hi) / 2
        value = rate(follow(orders[0], growth, mid))
        if value > rate(orders[1]):
            hi = mid
        else:
            lo = mid
    assert abs(value - rate(orders[1])) < 1e-8
    write(
        "matched_training",
        [
            dict(
                first=b["entry"][t][0],
                last=b["end"][t][-1],
                fraction=mid,
                trade_per_month=value,
            )
        ],
    )
    return mid


def account(target, growth, bp):
    prev = prior(target, growth)
    nav = np.ones(len(target))
    for _ in range(8):
        turnover = np.abs(target * nav[:, None] - prev).sum(1)
        nav = 1 - turnover * bp / 10000
    assert (
        abs(nav + np.abs(target * nav[:, None] - prev).sum(1) * bp / 1e4 - 1).max()
        < 1e-10
    )
    gross = (target * growth).sum(1)
    net = nav * gross - 1
    return prev, turnover, gross - 1, net


def annual(g):
    net = g.net.to_numpy()
    path = np.r_[1, np.cumprod(1 + net)]
    return dict(
        months=len(g),
        cagr=(path[-1] ** (12 / len(g)) - 1) * 100,
        ann_mean=net.mean() * 1200,
        annual_vol=net.std(ddof=1) * np.sqrt(12) * 100,
        annual_turn=g.turnover.mean() * 12,
        monthly_drawdown=(path / np.maximum.accumulate(path) - 1).min() * 100,
        fee_drag=(g.gross - g.net).mean() * 1200,
    )


def main():
    data = pd.read_csv(OUT / "predictions.csv.gz")
    scale = partial_fit()
    results = []
    logs = []
    decomps = []
    skill = []
    pairs = []
    holdings = []
    switches = []
    for lab in ["49", "12", "ETF"]:
        b = panel(lab)
        isel = b["yr"] >= b["first"]
        s = b["s"][isel]
        px = b["px"]
        yrs = b["yr"][isel]
        nt, na = b["y"][isel].shape
        df = data[data.panel == lab].copy()
        assert df.shape[0] == nt * na and np.all(
            df.asset.values.reshape(nt, na) == np.array(b["tick"][:-1])
        )
        assert np.allclose(df.realised.values.reshape(nt, na), b["y"][isel])
        assert np.array_equal(pd.to_datetime(df.signal.values[::na]), b["signal"][isel])
        elig = b["eligible"][isel]
        k = b["k"]
        next_s = np.r_[s[1:], np.where(b["dates"] == b["end"][isel][-1])[0][0] - 1]
        growth = px[next_s + 1] / px[s + 1]
        assert np.allclose(growth[:, :na], 1 + b["y"][isel])
        times = dict(
            panel=lab,
            signal=b["signal"][isel],
            entry=b["entry"][isel],
            end=b["end"][isel],
        )
        sub = {"full": np.ones(nt, bool)}
        if lab == "ETF":
            sub.update(early=yrs < 2020, late=yrs >= 2020)
        else:
            sub.update(early=yrs < 2000, late=yrs >= 2000)
        targets_by = {"equal": np.tile(np.r_[np.ones(na) / na, 0.0], (nt, 1))}
        for mod in ["momentum", "skip", "forest", "classifier"]:
            score = df[mod].values.reshape(nt, na)
            base = targets(score, elig, k, k)
            targets_by[mod] = base
            if mod != "skip":
                targets_by[mod + "_hold"] = targets(score, elig, k, round(1.4 * k))
            q = rankdata(score, axis=1)
            r = rankdata(b["y"][isel], axis=1)
            ic = ((q - q.mean(1)[:, None]) * (r - r.mean(1)[:, None])).mean(1) / (
                q.std(1) * r.std(1)
            )
            hits = (b["hit"][isel] * (base[:, :-1] > 0)).sum(1)
            for phase, sel in sub.items():
                skill.append(
                    dict(
                        panel=lab,
                        model=mod,
                        slice=phase,
                        months=sel.sum(),
                        slots=k,
                        ic=ic[sel].mean(),
                        hits=hits[sel].mean(),
                        active=(base[sel, :-1] > 0).sum(1).mean(),
                    )
                )
            decomps.append(pd.DataFrame(dict(**times, model=mod, ic=ic, hits=hits)))
        targets_by["partial"] = follow(targets_by["momentum"], growth, scale)
        immediate = targets_by["momentum"]
        held = targets_by["momentum_hold"]
        included = (held - immediate)[:, :-1] > 1e-10
        displaced = (held - immediate)[:, :-1] < -1e-10
        assert np.all(included.sum(1) == displaced.sum(1))
        for j in range(nt):
            extra = 0
            for i in np.flatnonzero(included[j] | displaced[j]):
                switches.append(
                    dict(
                        panel=lab,
                        entry=times["entry"][j],
                        asset=b["tick"][i],
                        choice="kept" if included[j, i] else "displaced",
                        ret=growth[j, i] - 1,
                    )
                )
                extra += (held[j, i] - immediate[j, i]) * (growth[j, i] - 1)
            assert abs(extra - (held[j] - immediate[j]) @ growth[j]) < 1e-10
        for lag in [1, 2]:
            gross_fwd = px[next_s + lag] / px[s + lag]
            for name, t in targets_by.items():
                for bp in ([0, 5, 10, 25] if lag == 1 else [5]):
                    prev, turn, gross, net = account(t, gross_fwd, bp)
                    v = pd.DataFrame(
                        dict(
                            **times,
                            model=name,
                            bps=bp,
                            lag=lag,
                            turnover=turn,
                            gross=gross,
                            net=net
                        )
                    )
                    if lag == 1 and bp == 5:
                        logs.append(v)
                        if name in [
                            "momentum",
                            "momentum_hold",
                            "classifier",
                            "forest",
                        ]:
                            rr, cc = np.nonzero((t > 0) | (prev > 0))
                            holdings.append(
                                pd.DataFrame(
                                    dict(
                                        panel=lab,
                                        model=name,
                                        signal=times["signal"][rr],
                                        entry=times["entry"][rr],
                                        asset=np.array(b["tick"])[cc],
                                        before=prev[rr, cc],
                                        target=t[rr, cc],
                                        trade=t[rr, cc] * (1 - turn[rr] * 0.0005)
                                        - prev[rr, cc],
                                        gross_asset=growth[rr, cc] - 1,
                                    )
                                )
                            )
                    for phase, mask in sub.items():
                        results.append(
                            dict(
                                panel=lab,
                                model=name,
                                bps=bp,
                                lag=lag,
                                slice=phase,
                                **annual(v.loc[mask])
                            )
                        )
        M = pd.concat([x for x in logs if x.panel.iloc[0] == lab])
        pivot = lambda col: M.pivot(index="entry", columns="model", values=col)
        net = pivot("net")
        turn = pivot("turnover")
        before = pivot("gross")
        for a, z in [
            ("momentum_hold", "momentum"),
            ("momentum_hold", "equal"),
            ("momentum_hold", "partial"),
            ("classifier", "forest"),
            ("classifier_hold", "forest_hold"),
            ("classifier", "momentum"),
            ("forest", "momentum"),
        ]:
            for phase, mask in sub.items():
                g = np.stack(
                    [
                        (net[a] - net[z]) * 1200,
                        (turn[a] - turn[z]) * 12,
                        (before[a] - before[z]) * 1200,
                    ],
                    axis=1,
                )[mask]
                for l in ([6, 12, 24] if phase == "full" else [12]):
                    samples = boot(g, l)
                    for j, name in enumerate(
                        ["annual_mean_pp", "turnover", "before_pp"]
                    ):
                        pairs.append(
                            dict(
                                panel=lab,
                                model=a,
                                reference=z,
                                slice=phase,
                                measure=name,
                                block=l,
                                change=g[:, j].mean(),
                                **ci(samples[:, j])
                            )
                        )
        print("Scored", lab, nt, k, flush=True)
    write("rotation_scores", results)
    write("rotation_pairs", pairs)
    write("rotation_months", pd.concat(logs), True)
    write("holdings", pd.concat(holdings), True)
    write("switches", switches)
    write("ranking_skill", skill)
    write("ranking_months", pd.concat(decomps), True)


if __name__ == "__main__":
    main()
